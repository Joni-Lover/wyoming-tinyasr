"""Protocol tests with a fake recognizer; the real library is covered by the benchmark (bench/)."""

import asyncio
import gzip
import hashlib
import http.client
import json
import socket
import socketserver
import sys
import tempfile
import threading
import unittest
import wave
from array import array
from functools import partial
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from wyoming.asr import Transcribe, Transcript
from wyoming.audio import AudioChunk, AudioStart, AudioStop
from wyoming.client import AsyncTcpClient
from wyoming.error import Error
from wyoming.info import Describe, Info
from wyoming.server import AsyncServer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tinyasr"))
import server  # noqa: E402

PCM = b"\x01\x00" * 16000  # one second


class Supervisor(BaseHTTPRequestHandler):
    received: dict = {}

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        Supervisor.received.update(path=self.path, auth=self.headers["Authorization"], body=json.loads(body))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args) -> None:
        pass


class FakeListener:
    def __init__(self) -> None:
        self.ended = False
        self.closed = False

    def heard_end(self, audio: bytearray) -> bool:
        return self.ended

    def close(self) -> None:
        self.closed = True


class FakeModel:
    def __init__(self, name: str = "en-ru-uk", languages: tuple = ("en", "ru", "uk")) -> None:
        self.name, self.languages = name, list(languages)
        self.calls: list[tuple[int, str]] = []
        self.hints: list[tuple[list, list]] = []
        self.fails = False
        self.text = "включи свет"
        self.turn = FakeListener()

    def transcribe(self, pcm: bytes, language: str, names: list, terms: list) -> str:
        if self.fails:
            raise RuntimeError("boom")
        self.calls.append((len(pcm), language))
        self.hints.append((names, terms))
        return self.text

    def listener(self, language: str) -> FakeListener:
        return self.turn


class ServerTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.save_dir = Path(folder.name) / "saved"
        self.recognizer = FakeModel()
        self.other = FakeModel("fr-de", ("fr", "de"))
        self.options = dict(server.DEFAULTS)
        self.server = AsyncServer.from_uri("tcp://127.0.0.1:0")
        handler = partial(server.Handler, [self.recognizer, self.other], self.options, self.save_dir, asyncio.Lock())
        await self.server.start(handler)
        self.port = self.server._server.sockets[0].getsockname()[1]

    async def asyncTearDown(self) -> None:
        await self.server.stop()

    async def ask(self, *events):
        """Send the events as Home Assistant does and return the answer."""
        async with AsyncTcpClient("127.0.0.1", self.port) as client:
            for event in events:
                await client.write_event(event.event())
            return await asyncio.wait_for(client.read_event(), 10)

    async def recognize(self, language="ru", rate=16000, pcm=PCM):
        return await self.ask(
            Transcribe(language=language),
            AudioStart(rate=rate, width=2, channels=1),
            AudioChunk(rate=rate, width=2, channels=1, audio=pcm),
            AudioStop(),
        )

    async def test_describe(self) -> None:
        program = Info.from_event(await self.ask(Describe())).asr[0]
        self.assertEqual(program.name, "tinyasr")
        self.assertEqual([model.languages for model in program.models], [["en", "ru", "uk"], ["fr", "de"]])

    async def test_the_language_picks_the_model(self) -> None:
        answer = Transcript.from_event(await self.recognize(language="de-CH"))
        self.assertEqual(answer.language, "de")
        self.assertEqual(self.other.calls, [(len(PCM), "de")])
        self.assertEqual(self.recognizer.calls, [])

    async def test_hints_come_from_the_options_and_the_request(self) -> None:
        self.options["hints"] = ["торшер"]
        await self.ask(
            Transcribe(language="ru", transcript_names=["Аквара"], transcript_terms=["бризер"]),
            AudioStart(rate=16000, width=2, channels=1),
            AudioStop(),
        )
        self.assertEqual(self.recognizer.hints, [(["торшер", "Аквара"], ["бризер"])])

    async def test_end_of_turn_answers_before_the_audio_stops(self) -> None:
        self.options.update(end_of_turn=True, save_audio=True)
        self.recognizer.turn.ended = True
        answer = await self.ask(
            Transcribe(language="ru"),
            AudioStart(rate=16000, width=2, channels=1),
            AudioChunk(rate=16000, width=2, channels=1, audio=PCM),
        )
        self.assertEqual(Transcript.from_event(answer).text, "включи свет")
        self.assertEqual(len(list(self.save_dir.glob("*.wav"))), 1)

    async def test_end_of_turn_without_words_keeps_listening(self) -> None:
        self.options["end_of_turn"] = True
        self.recognizer.turn.ended = True
        self.recognizer.text = ""
        answer = Transcript.from_event(await self.recognize())
        self.assertEqual(answer.text, "")
        self.assertEqual(len(self.recognizer.calls), 2)  # at the pause and at the end of the audio

    async def test_transcript(self) -> None:
        answer = Transcript.from_event(await self.recognize(language="en-US"))
        self.assertEqual(answer.text, "включи свет")
        self.assertEqual(self.recognizer.calls, [(len(PCM), "en")])
        self.assertFalse(self.save_dir.exists())

    async def test_errors_are_reported(self) -> None:
        for name, request in (
            ("language", partial(self.recognize, language="ja")),
            ("sample rate", partial(self.recognize, rate=8000)),
        ):
            with self.subTest(name), self.assertLogs("tinyasr", "ERROR"):
                self.assertTrue(Error.is_type((await request()).type))
        self.recognizer.fails = True
        with self.assertLogs("tinyasr", "ERROR"):
            self.assertIn("boom", Error.from_event(await self.recognize()).text)

    async def test_text_is_logged_only_on_request(self) -> None:
        with self.assertLogs("tinyasr", "INFO") as quiet:
            await self.recognize()
        self.assertNotIn("включи", "".join(quiet.output))
        self.options["log_text"] = True
        with self.assertLogs("tinyasr", "INFO") as loud:
            await self.recognize()
        self.assertIn("включи свет", "".join(loud.output))

    async def test_saved_audio_is_limited(self) -> None:
        self.options.update(save_audio=True, save_limit=2)
        self.save_dir.mkdir()
        (self.save_dir / "keep-me.wav").write_bytes(b"not ours")
        for length in (100, 200, 300):
            await self.recognize(pcm=b"\x00\x00" * length)
        saved = sorted(path for path in self.save_dir.glob("*.wav") if path.name != "keep-me.wav")
        lengths = []
        for path in saved:
            with wave.open(str(path), "rb") as wav:
                self.assertEqual((wav.getframerate(), wav.getsampwidth(), wav.getnchannels()), (16000, 2, 1))
                lengths.append(wav.getnframes())
        self.assertEqual(lengths, [200, 300])
        self.assertTrue((self.save_dir / "keep-me.wav").exists())


class PrepareTest(unittest.TestCase):
    PAD = int(server.SILENCE * server.RATE)

    def speech(self, *values: int) -> list[float]:
        """The samples between the added silence."""
        result = server.prepare(array("h", values).tobytes())
        self.assertEqual(list(result[: self.PAD]), [0.0] * self.PAD)
        self.assertEqual(list(result[-self.PAD :]), [0.0] * self.PAD)
        return list(result[self.PAD : -self.PAD])

    def test_quiet_speech_is_made_louder(self) -> None:
        self.assertEqual([round(x, 4) for x in self.speech(100, -200, 50)], [0.15, -0.3, 0.075])

    def test_loud_speech_and_silence_keep_their_level(self) -> None:
        self.assertEqual(self.speech(16384, -32768), [0.5, -1.0])
        self.assertEqual(self.speech(0, 0), [0.0, 0.0])

    def test_no_audio(self) -> None:
        self.assertEqual(len(server.prepare(b"")), 0)


class ModelTest(unittest.TestCase):
    def test_a_loaded_model_knows_its_name_and_languages(self) -> None:
        with mock.patch.object(server.C, "CDLL") as library:
            library.return_value.tinyasr_lang_count.return_value = 2
            library.return_value.tinyasr_lang.side_effect = [b"fr", b"de"]
            model = server.TinyAsr("lib.so", "fr-de", "fr-de.tzf", "vad.onnx", 4, 1)
        self.assertEqual((model.name, model.languages), ("fr-de", ["fr", "de"]))

    def test_the_dockerfile_builds_the_commit_of_the_catalog(self) -> None:
        folder = Path(server.__file__).parent
        self.assertIn(f"ARG TINYASR_COMMIT={server.COMMIT}\n", (folder / "Dockerfile").read_text("utf-8"))
        schema = (folder / "config.yaml").read_text("utf-8")
        self.assertIn(f"list({'|'.join(server.MODELS)})", schema)

    def test_plain_and_variant_language_codes(self) -> None:
        models = [FakeModel("uz", ("uz-Latn", "uz-Cyrl")), FakeModel()]
        for asked, code, model in (("uz-cyrl", "uz-Cyrl", 0), ("uz", "uz", 0), ("en-US", "en", 1), (None, "ru", 1)):
            with self.subTest(asked):
                self.assertEqual(server.find_model(models, asked), (models[model], code))
        self.assertIsNone(server.find_model(models, "ja"))

    def test_a_model_is_downloaded_once_and_verified(self) -> None:
        packed = gzip.compress(b"model")
        checksum = hashlib.sha1(b"blob %d\0%s" % (len(packed), packed)).hexdigest()
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(server.MODELS, {"fr-de": checksum}):
            source, target = Path(folder) / "fr-de.tzf.gz", Path(folder) / "models"
            source.write_bytes(packed)
            url = Path(folder).as_uri() + "/{name}.tzf.gz"
            target.mkdir()
            (target / "fr-de-000000000000.tzf").write_bytes(b"old")
            with self.assertLogs("tinyasr", "INFO"):
                path = server.fetch_model("fr-de", target, url)
            self.assertEqual(path.read_bytes(), b"model")
            self.assertEqual(list(target.iterdir()), [path])
            source.unlink()
            self.assertEqual(server.fetch_model("fr-de", target, url), path)  # no second download

    def test_a_changed_download_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "fr-de.tzf.gz").write_bytes(gzip.compress(b"something else"))
            url = Path(folder).as_uri() + "/{name}.tzf.gz"
            with self.assertRaisesRegex(OSError, "damaged"), self.assertLogs("tinyasr", "INFO"):
                server.fetch_model("fr-de", Path(folder) / "models", url)
            self.assertFalse((Path(folder) / "models").exists())


class StartupTest(unittest.TestCase):
    def test_options_override_the_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "options.json"
            self.assertEqual(server.load_options(path), server.DEFAULTS)
            path.write_text('{"beam": 1}', "utf-8")
            self.assertEqual(server.load_options(path), server.DEFAULTS | {"beam": 1})

    def test_discovery(self) -> None:
        httpd = HTTPServer(("127.0.0.1", 0), Supervisor)
        self.addCleanup(httpd.server_close)
        connection = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=10)
        received = self.announce_to(httpd, connection, {"Authorization": "Bearer secret"})
        self.assertEqual(received["auth"], "Bearer secret")

    @unittest.skipUnless(hasattr(socket, "AF_UNIX"), "no Unix sockets on this system")
    def test_discovery_over_the_supervisor_socket(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "supervisor.sock")
            httpd = socketserver.UnixStreamServer(path, Supervisor)
            self.addCleanup(httpd.server_close)
            connection, headers = server.supervisor({"SUPERVISOR_SOCKET": path, "SUPERVISOR_TOKEN": "secret"})
            self.assertIsNone(self.announce_to(httpd, connection, headers)["auth"])

    def test_supervisor_connection(self) -> None:
        connection, headers = server.supervisor({"SUPERVISOR_TOKEN": "secret"})
        self.assertEqual((connection.host, headers), ("supervisor", {"Authorization": "Bearer secret"}))
        self.assertIsNone(server.supervisor({}))

    def announce_to(self, httpd, connection, headers) -> dict:
        Supervisor.received = {}
        threading.Thread(target=httpd.handle_request, daemon=True).start()
        with self.assertLogs("tinyasr", "INFO"):
            server.announce(connection, headers)
        received = Supervisor.received
        self.assertEqual(received["path"], "/discovery")
        self.assertEqual(received["body"]["service"], "wyoming")
        self.assertRegex(received["body"]["config"]["uri"], r"^tcp://.+:10300$")
        return received


if __name__ == "__main__":
    unittest.main()
