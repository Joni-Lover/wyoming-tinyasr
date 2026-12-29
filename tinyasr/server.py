"""Wyoming speech-to-text server around libtinyasr, the Home Assistant app."""

import argparse
import asyncio
import ctypes as C
import http.client
import json
import logging
import os
import socket
import time
import wave
from array import array
from collections.abc import Mapping
from datetime import datetime
from functools import partial
from pathlib import Path

from wyoming.asr import Transcribe, Transcript
from wyoming.audio import AudioChunk, AudioStart, AudioStop
from wyoming.error import Error
from wyoming.event import Event
from wyoming.info import AsrModel, AsrProgram, Attribution, Describe, Info
from wyoming.server import AsyncEventHandler, AsyncServer

_LOGGER = logging.getLogger("tinyasr")

PORT = 10300
RATE, WIDTH, CHANNELS = 16000, 2, 1
LANGUAGES = ["en", "ru", "uk"]  # of the en-ru-uk model
DEFAULTS = {"beam": 4, "threads": 3, "log_text": False, "save_audio": False, "save_limit": 500}
# The model misses words in quiet speech and at the very edges of a recording; both values are measured,
# see docs/BENCHMARK.md.
PEAK = 0.3  # quieter recordings are made louder up to this share of full scale
SILENCE = 0.3  # seconds added before and after the command

INFO = Info(
    asr=[
        AsrProgram(
            name="tinyasr",
            description="TinyASR speech-to-text",
            attribution=Attribution(name="dkaraush", url="https://github.com/dkaraush/tinyasr"),
            installed=True,
            version=None,
            models=[
                AsrModel(
                    name="en-ru-uk",
                    description="English, Russian and Ukrainian",
                    attribution=Attribution(name="dkaraush", url="https://github.com/dkaraush/tinyasr"),
                    installed=True,
                    version=None,
                    languages=LANGUAGES,
                )
            ],
        )
    ]
)


def prepare(pcm: bytes) -> array:
    """16-bit audio as the float samples the model gets: loud enough and with silence around it."""
    samples = array("h", pcm)
    if not samples:
        return array("f")
    peak = max(map(abs, samples))
    scale = max(1 / 32768, PEAK / peak) if peak else 1 / 32768
    silence = array("f", [0.0]) * int(SILENCE * RATE)
    return silence + array("f", map(scale.__mul__, samples)) + silence


class TinyAsr:
    """The file (full-context) mode of the C API, see include/tinyasr.h."""

    def __init__(self, library: str, model: str, vad: str, beam: int, threads: int) -> None:
        self.lib = C.CDLL(library)
        ptr, text, size, floats = C.c_void_p, C.c_char_p, C.c_size_t, C.POINTER(C.c_float)
        for name, result, arguments in (
            ("tinyasr_load_file", ptr, [text, text, text, size]),
            ("tinyasr_set_threads", None, [ptr, C.c_uint32]),
            ("tinyasr_file_new", ptr, [ptr, text, C.c_uint32, text, size]),
            ("tinyasr_file_push", None, [ptr, floats, size]),
            ("tinyasr_file_finish", None, [ptr]),
            ("tinyasr_file_next", text, [ptr]),
            ("tinyasr_file_free", None, [ptr]),
        ):
            function = getattr(self.lib, name)
            function.restype, function.argtypes = result, arguments
        self.beam = beam
        error = C.create_string_buffer(512)
        self.models = self.lib.tinyasr_load_file(model.encode(), vad.encode(), error, len(error))
        if not self.models:
            raise RuntimeError(error.value.decode())
        self.lib.tinyasr_set_threads(self.models, threads)

    def transcribe(self, pcm: bytes, language: str) -> str:
        samples = prepare(pcm)
        if not samples:
            return ""
        error = C.create_string_buffer(512)
        job = self.lib.tinyasr_file_new(self.models, language.encode(), self.beam, error, len(error))
        if not job:
            raise RuntimeError(error.value.decode())
        words: list[str] = []
        try:
            pointer = (C.c_float * len(samples)).from_buffer(samples)
            self.lib.tinyasr_file_push(job, pointer, len(samples))
            self.lib.tinyasr_file_finish(job)
            while (piece := self.lib.tinyasr_file_next(job)) is not None:
                words += [word["text"] for word in json.loads(piece)]
        finally:
            self.lib.tinyasr_file_free(job)
        return " ".join(" ".join(words).split())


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
    def __init__(self, recognizer, options: dict, save_dir: Path, lock: asyncio.Lock, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.recognizer, self.options, self.save_dir, self.lock = recognizer, options, save_dir, lock
        self.language = "ru"
        self.audio = bytearray()

    async def handle_event(self, event: Event) -> bool:
        if Describe.is_type(event.type):
            await self.write_event(INFO.event())
        elif Transcribe.is_type(event.type):
            if language := Transcribe.from_event(event).language:
                self.language = language.split("-")[0].lower()
        elif AudioStart.is_type(event.type):
            self.audio.clear()
        elif AudioChunk.is_type(event.type):
            chunk = AudioChunk.from_event(event)
            if (chunk.rate, chunk.width, chunk.channels) != (RATE, WIDTH, CHANNELS):
                return await self.fail(f"expected {RATE} Hz, 16-bit mono audio")
            self.audio += chunk.audio
        elif AudioStop.is_type(event.type):
            await self.recognize(bytes(self.audio))
            return False
        return True

    async def recognize(self, pcm: bytes) -> None:
        if self.options["save_audio"]:
            try:
                save_wav(self.save_dir, pcm, self.options["save_limit"])
            except OSError as error:
                _LOGGER.warning("cannot save the audio: %s", error)
        if self.language not in LANGUAGES:
            await self.fail(f"unsupported language: {self.language}")
            return
        try:
            async with self.lock:  # one recognition at a time
                started = time.monotonic()
                text = await asyncio.to_thread(self.recognizer.transcribe, pcm, self.language)
                seconds = time.monotonic() - started
        except Exception as error:
            _LOGGER.exception("recognition failed")
            await self.fail(f"recognition failed: {error}")
            return
        _LOGGER.info("%.1f s of audio, recognized in %.2f s", len(pcm) / (RATE * WIDTH), seconds)
        if self.options["log_text"]:
            _LOGGER.info("text: %s", text)
        await self.write_event(Transcript(text=text, language=self.language).event())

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


async def main() -> None:
    here = Path(__file__).parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", default=str(here / "libtinyasr.so"))
    parser.add_argument("--model", default=str(here / "en-ru-uk.tzf"))
    parser.add_argument("--vad", default=str(here / "silero_vad.onnx"))
    parser.add_argument("--options", type=Path, default=Path("/data/options.json"))
    parser.add_argument("--save-dir", type=Path, default=Path("/config/recordings"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    options = load_options(args.options)
    recognizer = TinyAsr(args.library, args.model, args.vad, options["beam"], options["threads"])
    server = AsyncServer.from_uri(f"tcp://0.0.0.0:{PORT}")
    await server.start(partial(Handler, recognizer, options, args.save_dir, asyncio.Lock()))
    _LOGGER.info("ready: beam %d, %d threads", options["beam"], options["threads"])
    if target := supervisor(os.environ):
        await asyncio.to_thread(announce, *target)
    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
