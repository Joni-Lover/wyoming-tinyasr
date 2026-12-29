"""Wyoming speech-to-text server around libtinyasr, the Home Assistant app."""

import argparse
import asyncio
import ctypes as C
import gzip
import hashlib
import http.client
import json
import logging
import os
import socket
import time
import urllib.request
import wave
from array import array
from collections.abc import Mapping
from datetime import datetime
from functools import partial
from pathlib import Path

from catalog import BUILT_IN, COMMIT, MODELS
from wyoming.asr import Transcribe, Transcript
from wyoming.audio import AudioChunk, AudioStart, AudioStop
from wyoming.error import Error
from wyoming.event import Event
from wyoming.info import AsrModel, AsrProgram, Attribution, Describe, Info
from wyoming.server import AsyncEventHandler, AsyncServer

_LOGGER = logging.getLogger("tinyasr")

PORT = 10300
RATE, WIDTH, CHANNELS = 16000, 2, 1
MODEL_URL = f"https://raw.githubusercontent.com/dkaraush/tinyasr/{COMMIT}/models/{{name}}.tzf.gz"
DEFAULTS = {
    "models": [BUILT_IN],
    "hints": [],
    "end_of_turn": False,
    "beam": 4,
    "threads": 3,
    "log_text": False,
    "save_audio": False,
    "save_limit": 500,
}
# The model misses words in quiet speech and at the very edges of a recording; both values are measured,
# see docs/BENCHMARK.md.
PEAK = 0.3  # quieter recordings are made louder up to this share of full scale
SILENCE = 0.3  # seconds added before and after the command
LIVE_CHUNK = RATE // 10 * WIDTH  # bytes of audio looked at together while it arrives
LIVE_GAIN = 30  # at most this many times louder while the whole recording is not known yet


def fetch_model(name: str, folder: Path, url: str = MODEL_URL) -> Path:
    """The model file on disk, downloaded and verified on first use."""
    checksum = MODELS[name]
    path = folder / f"{name}-{checksum[:12]}.tzf"
    if path.exists():
        return path
    _LOGGER.info("downloading the %s model", name)
    with urllib.request.urlopen(url.format(name=name), timeout=60) as response:
        data = response.read()
    if hashlib.sha1(b"blob %d\0%s" % (len(data), data)).hexdigest() != checksum:
        raise OSError("the downloaded file is damaged or was changed")
    folder.mkdir(parents=True, exist_ok=True)
    unfinished = path.with_suffix(".part")
    unfinished.write_bytes(gzip.decompress(data))
    unfinished.replace(path)
    for old in folder.glob(f"{name}-????????????.tzf"):  # of an earlier version of the app
        if old != path:
            old.unlink()
    return path


def describe(models: list) -> Info:
    """What Home Assistant is told about the server."""
    attribution = Attribution(name="dkaraush", url="https://github.com/dkaraush/tinyasr")
    return Info(
        asr=[
            AsrProgram(
                name="tinyasr",
                description="TinyASR speech-to-text",
                attribution=attribution,
                installed=True,
                version=None,
                models=[
                    AsrModel(
                        name=model.name,
                        description=model.name,
                        attribution=attribution,
                        installed=True,
                        version=None,
                        languages=model.languages,
                    )
                    for model in models
                ],
            )
        ]
    )


def find_model(models: list, language: str | None):
    """The first model that has the language, with the code to ask it for; None if there is none."""
    if language is None:  # Home Assistant always names one
        language = "ru" if any("ru" in model.languages for model in models) else models[0].languages[0]
    wanted = language.replace("_", "-").lower()
    for model in models:
        for code in model.languages:
            if code.lower() == wanted:
                return model, code
    primary = wanted.split("-")[0]
    for model in models:
        if any(code.split("-")[0].lower() == primary for code in model.languages):
            return model, primary
    return None


def loudness(peak: int) -> float:
    """What to multiply 16-bit samples by to get floats, making quiet audio louder."""
    return max(1 / 32768, PEAK / peak) if peak else 1 / 32768


def prepare(pcm: bytes) -> array:
    """16-bit audio as the float samples the model gets: loud enough and with silence around it."""
    samples = array("h", pcm)
    if not samples:
        return array("f")
    scale = loudness(max(map(abs, samples)))
    silence = array("f", [0.0]) * int(SILENCE * RATE)
    return silence + array("f", map(scale.__mul__, samples)) + silence


class TinyAsr:
    """One model behind the C API, see include/tinyasr.h: whole recordings, and live audio for the end of turn."""

    def __init__(self, library: str, name: str, model: str, vad: str, beam: int, threads: int) -> None:
        self.lib = C.CDLL(library)
        ptr, text, size, floats = C.c_void_p, C.c_char_p, C.c_size_t, C.POINTER(C.c_float)
        for symbol, result, arguments in (
            ("tinyasr_load_file", ptr, [text, text, text, size]),
            ("tinyasr_set_threads", None, [ptr, C.c_uint32]),
            ("tinyasr_file_new", ptr, [ptr, text, C.c_uint32, text, size]),
            ("tinyasr_file_push", None, [ptr, floats, size]),
            ("tinyasr_file_finish", None, [ptr]),
            ("tinyasr_file_next", text, [ptr]),
            ("tinyasr_file_free", None, [ptr]),
            ("tinyasr_file_set_context", None, [ptr, text, text, text, C.c_float]),
            ("tinyasr_lang_count", C.c_uint32, [ptr]),
            ("tinyasr_lang", text, [ptr, C.c_uint32]),
            ("tinyasr_session_new", ptr, [ptr, text, ptr, C.c_uint32, C.c_int, text, size]),
            ("tinyasr_session_push", text, [ptr, floats, size]),
            ("tinyasr_session_free", None, [ptr]),
        ):
            function = getattr(self.lib, symbol)
            function.restype, function.argtypes = result, arguments
        self.name, self.beam = name, beam
        error = C.create_string_buffer(512)
        self.models = self.lib.tinyasr_load_file(model.encode(), vad.encode(), error, len(error))
        if not self.models:
            raise RuntimeError(error.value.decode())
        self.lib.tinyasr_set_threads(self.models, threads)
        count = self.lib.tinyasr_lang_count(self.models)
        self.languages = [self.lib.tinyasr_lang(self.models, i).decode() for i in range(count)]

    def listener(self, language: str) -> "TurnListener":
        error = C.create_string_buffer(512)
        # greedy and low-CPU: only the end of turn is taken from it, the text comes from transcribe()
        session = self.lib.tinyasr_session_new(self.models, language.encode(), None, 1, 1, error, len(error))
        if not session:
            raise RuntimeError(error.value.decode())
        return TurnListener(self.lib, session)

    def transcribe(self, pcm: bytes, language: str, names: list[str], terms: list[str]) -> str:
        samples = prepare(pcm)
        if not samples:
            return ""
        error = C.create_string_buffer(512)
        job = self.lib.tinyasr_file_new(self.models, language.encode(), self.beam, error, len(error))
        if not job:
            raise RuntimeError(error.value.decode())
        words: list[str] = []
        try:
            if names or terms:  # words to favour, names first
                title, description = ", ".join(names).encode(), ", ".join(terms).encode()
                self.lib.tinyasr_file_set_context(job, title, description, None, 0.0)
            pointer = (C.c_float * len(samples)).from_buffer(samples)
            self.lib.tinyasr_file_push(job, pointer, len(samples))
            self.lib.tinyasr_file_finish(job)
            while (piece := self.lib.tinyasr_file_next(job)) is not None:
                words += [word["text"] for word in json.loads(piece)]
        finally:
            self.lib.tinyasr_file_free(job)
        return " ".join(" ".join(words).split())


class TurnListener:
    """Asks TinyASR, while the audio arrives, whether the speaker has finished."""

    def __init__(self, lib, session) -> None:
        self.lib, self.session = lib, session
        self.position, self.peak = 0, 0

    def heard_end(self, audio: bytearray) -> bool:
        """Look at what was added to `audio` since the last call."""
        ended = False
        while len(audio) - self.position >= LIVE_CHUNK:
            part = array("h", audio[self.position : self.position + LIVE_CHUNK])
            self.position += LIVE_CHUNK
            self.peak = max(self.peak, max(map(abs, part)))
            samples = array("f", map(min(loudness(self.peak), LIVE_GAIN / 32768).__mul__, part))
            pointer = (C.c_float * len(samples)).from_buffer(samples)
            events = json.loads(self.lib.tinyasr_session_push(self.session, pointer, len(samples)) or b"[]")
            ended |= any(event["type"] == "eou" and event["p"] > 0.5 for event in events)
        return ended

    def close(self) -> None:
        self.lib.tinyasr_session_free(self.session)


def save_wav(directory: Path, pcm: bytes, limit: int) -> None:
    """Keep the last `limit` requests; the names sort by time."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{datetime.now():%Y%m%d-%H%M%S-%f}.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(CHANNELS)
        wav.setsampwidth(WIDTH)
        wav.setframerate(RATE)
        wav.writeframes(pcm)
    # only files named as above: the folder is shared, and the user may keep other things there
    for old in sorted(directory.glob("????????-??????-??????.wav"))[:-limit]:
        old.unlink()


class Handler(AsyncEventHandler):
    def __init__(self, models: list, options: dict, save_dir: Path, lock: asyncio.Lock, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.models, self.options, self.save_dir, self.lock = models, options, save_dir, lock
        self.language: str | None = None
        self.names: list[str] = []
        self.terms: list[str] = []
        self.audio = bytearray()
        self.listener = None
        self.answered = False  # the text went out before the client stopped sending

    async def handle_event(self, event: Event) -> bool:
        if Describe.is_type(event.type):
            await self.write_event(describe(self.models).event())
        elif Transcribe.is_type(event.type):
            request = Transcribe.from_event(event)
            self.language = request.language or self.language
            self.names, self.terms = request.transcript_names or [], request.transcript_terms or []
        elif AudioStart.is_type(event.type):
            self.start()
        elif AudioChunk.is_type(event.type):
            chunk = AudioChunk.from_event(event)
            if (chunk.rate, chunk.width, chunk.channels) != (RATE, WIDTH, CHANNELS):
                return await self.fail(f"expected {RATE} Hz, 16-bit mono audio")
            if not self.answered:
                self.audio += chunk.audio
                if self.listener and await asyncio.to_thread(self.listener.heard_end, self.audio):
                    return await self.recognize(early=True)
        elif AudioStop.is_type(event.type):
            if not self.answered:
                self.keep_audio()
                await self.recognize()
            return False
        return True

    def start(self) -> None:
        self.audio.clear()
        self.answered = False
        self.stop_listening()
        if self.options["end_of_turn"] and (found := find_model(self.models, self.language)):
            model, language = found
            self.listener = model.listener(language)

    def stop_listening(self) -> None:
        if self.listener:
            self.listener.close()
            self.listener = None

    async def disconnect(self) -> None:
        self.stop_listening()

    def keep_audio(self) -> None:
        if self.options["save_audio"]:
            try:
                save_wav(self.save_dir, bytes(self.audio), self.options["save_limit"])
            except OSError as error:
                _LOGGER.warning("cannot save the audio: %s", error)

    async def recognize(self, early: bool = False) -> bool:
        """Answer with the text of the audio so far; False after an error.

        early: the speaker seems to have finished; say nothing yet if there are no words."""
        found = find_model(self.models, self.language)
        if not found:
            return await self.fail(f"unsupported language: {self.language}")
        model, language = found
        pcm = bytes(self.audio)
        names = self.options["hints"] + self.names
        try:
            async with self.lock:  # one recognition at a time
                started = time.monotonic()
                text = await asyncio.to_thread(model.transcribe, pcm, language, names, self.terms)
                seconds = time.monotonic() - started
        except Exception as error:
            _LOGGER.exception("recognition failed")
            return await self.fail(f"recognition failed: {error}")
        if early:
            if not text:
                return True
            self.keep_audio()
        _LOGGER.info("%.1f s of audio, recognized in %.2f s", len(pcm) / (RATE * WIDTH), seconds)
        if self.options["log_text"]:
            _LOGGER.info("text: %s", text)
        await self.write_event(Transcript(text=text, language=language).event())
        self.answered = True
        return True

    async def fail(self, message: str) -> bool:
        """Report to the client and close the connection."""
        _LOGGER.error(message)
        await self.write_event(Error(text=message).event())
        return False


def load_options(path: Path) -> dict:
    """The app options written by the Supervisor; defaults outside Home Assistant."""
    return DEFAULTS | (json.loads(path.read_text("utf-8")) if path.exists() else {})


class UnixConnection(http.client.HTTPConnection):
    """HTTP over the Unix socket the Supervisor gives every app."""

    def __init__(self, path: str) -> None:
        super().__init__("localhost", timeout=30)
        self.path = path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def supervisor(environ: Mapping[str, str]) -> tuple[http.client.HTTPConnection, dict[str, str]] | None:
    """The connection to the Supervisor API, None outside Home Assistant."""
    if path := environ.get("SUPERVISOR_SOCKET"):
        return UnixConnection(path), {}  # the socket identifies the app, no token
    if token := environ.get("SUPERVISOR_TOKEN"):  # Supervisors without the socket
        return http.client.HTTPConnection("supervisor", timeout=30), {"Authorization": f"Bearer {token}"}
    return None


def announce(connection: http.client.HTTPConnection, headers: dict[str, str]) -> None:
    """Let Home Assistant discover the server (the Wyoming integration)."""
    body = {"service": "wyoming", "config": {"uri": f"tcp://{socket.gethostname()}:{PORT}"}}
    try:
        connection.request("POST", "/discovery", json.dumps(body), headers | {"Content-Type": "application/json"})
        if (status := connection.getresponse().status) >= 300:
            raise OSError(f"HTTP {status}")
        _LOGGER.info("sent discovery information to Home Assistant")
    except (OSError, http.client.HTTPException) as error:
        _LOGGER.error("discovery failed, add the Wyoming integration manually: %s", error)
    finally:
        connection.close()


def load_models(options: dict, args: argparse.Namespace) -> list[TinyAsr]:
    """The chosen models; one that cannot be had is left out."""
    models = []
    for name in dict.fromkeys(options["models"] or DEFAULTS["models"]):
        try:
            path = args.built_in if name == BUILT_IN else fetch_model(name, args.models_dir)
            models.append(TinyAsr(args.library, name, str(path), args.vad, options["beam"], options["threads"]))
        except (KeyError, OSError, RuntimeError, http.client.HTTPException) as error:
            _LOGGER.error("cannot use the %s model: %s", name, error)
    if not models:
        raise SystemExit("no speech model could be loaded")
    return models


async def main() -> None:
    here = Path(__file__).parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", default=str(here / "libtinyasr.so"))
    parser.add_argument("--built-in", default=str(here / f"{BUILT_IN}.tzf"))
    parser.add_argument("--models-dir", type=Path, default=Path("/data/models"))
    parser.add_argument("--vad", default=str(here / "silero_vad.onnx"))
    parser.add_argument("--options", type=Path, default=Path("/data/options.json"))
    parser.add_argument("--save-dir", type=Path, default=Path("/config/recordings"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    options = load_options(args.options)
    models = load_models(options, args)
    server = AsyncServer.from_uri(f"tcp://0.0.0.0:{PORT}")
    await server.start(partial(Handler, models, options, args.save_dir, asyncio.Lock()))
    languages = sorted({code for model in models for code in model.languages})
    _LOGGER.info("ready: languages %s, beam %d, %d threads", ", ".join(languages), options["beam"], options["threads"])
    if target := supervisor(os.environ):
        await asyncio.to_thread(announce, *target)
    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
