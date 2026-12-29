"""Tests against fake Wyoming and Home Assistant servers on localhost."""

import array
import contextlib
import io
import json
import math
import os
import socketserver
import tempfile
import threading
import unittest
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from websockets.sync.server import serve

import bench
import fetch_data

LIGHT = {"match": True, "intent": {"name": "HassTurnOn"}, "details": {"domain": {"value": "light"}}, "targets": {}}


def make_wav(path: Path, first_byte: int, rate: int = 16000) -> None:
    """The first byte tells the fake servers which recording this is."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setframerate(rate)
        w.setsampwidth(2)
        w.setnchannels(1)
        w.writeframes(bytes([first_byte]) + bytes(6399))


def start(server) -> int:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server.socket.getsockname()[1]


class FakeWyoming(socketserver.StreamRequestHandler):
    """Answers by the first audio byte; byte 3 gets an error."""

    TEXTS = {1: "Включи свет.", 2: "что-то выдумал", 4: ""}

    def handle(self):
        audio, asked = b"", None
        while line := self.rfile.readline():
            header = json.loads(line)
            data = json.loads(self.rfile.read(header["data_length"])) if "data_length" in header else {}
            payload = self.rfile.read(header.get("payload_length", 0))
            if header["type"] == "transcribe":
                asked = data["language"]
            elif header["type"] == "audio-chunk":
                audio += payload
            elif header["type"] == "audio-stop":
                break
        assert asked == "ru" and len(audio) == 6400
        if audio[0] == 3:
            kind, data = "error", {"text": "boom"}
        else:
            kind, data = "transcript", {"text": self.TEXTS[audio[0]]}
        body = json.dumps(data).encode()
        self.wfile.write(json.dumps({"type": kind, "data_length": len(body)}).encode() + b"\n" + body)


class FakeHaStt(BaseHTTPRequestHandler):
    def do_POST(self):
        pcm = self.rfile.read(int(self.headers["Content-Length"]))
        assert self.path == "/api/stt/stt.fake"
        assert self.headers["Authorization"] == "Bearer secret"
        assert "language=ru" in self.headers["X-Speech-Content"]
        assert len(pcm) == 6400  # raw PCM, no WAV header
        body = json.dumps({"text": "включи свет", "result": "success"}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def fake_ha_websocket(ws):
    ws.send(json.dumps({"type": "auth_required"}))
    assert json.loads(ws.recv())["access_token"] == "secret"
    ws.send(json.dumps({"type": "auth_ok"}))
    request = json.loads(ws.recv())
    assert request["type"] == "conversation/agent/homeassistant/debug"
    results = [LIGHT if bench.words(s) == ["включи", "свет"] else None for s in request["sentences"]]
    ws.send(json.dumps({"id": 1, "type": "result", "success": True, "result": {"results": results}}))


class Metrics(unittest.TestCase):
    def test_wer_ignores_case_punctuation_and_yo(self):
        self.assertEqual(bench.words("Всё, включи!"), ["все", "включи"])
        self.assertEqual(bench.edit_distance(["а", "б", "в"], ["а", "в", "г"]), 2)
        self.assertEqual(bench.edit_distance(["а"], []), 1)

    def test_percentile_is_nearest_rank(self):
        values = [float(n) for n in range(20, 0, -1)]
        self.assertEqual(bench.percentile(values, 50), 10.0)
        self.assertEqual(bench.percentile(values, 95), 19.0)
        self.assertEqual(bench.percentile([7.0], 95), 7.0)

    def test_signature(self):
        self.assertIsNone(bench.signature(None))
        self.assertIsNone(bench.signature({**LIGHT, "match": False}))
        # "пять" and "5" are the same value
        a = {"match": True, "intent": {"name": "T"}, "details": {"minutes": {"value": 5, "text": "пять"}}}
        b = {"match": True, "intent": {"name": "T"}, "details": {"minutes": {"value": 5, "text": "5"}}}
        self.assertEqual(bench.signature(a), bench.signature(b))
        other = {**LIGHT, "targets": {"light.a": {"matched": True}}}
        self.assertNotEqual(bench.signature(LIGHT), bench.signature(other))


@unittest.skipIf(not hasattr(math, "sumprod"), "fetch_data.py needs Python 3.12+")
class Resampling(unittest.TestCase):
    @staticmethod
    def loudness_at_16k(hertz: int) -> float:
        tone = array.array("h", (round(10000 * math.sin(2 * math.pi * hertz * n / 48000)) for n in range(48000)))
        out = fetch_data.to_16k(tone, 48000)
        assert len(out) == 16000
        middle = out[1000:-1000]
        return math.sqrt(2 * sum(x * x for x in middle) / len(middle))

    def test_keeps_speech_and_removes_what_would_alias(self):
        self.assertAlmostEqual(self.loudness_at_16k(1000), 10000, delta=100)
        self.assertLess(self.loudness_at_16k(12000), 100)


class Dataset(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def test_init_adds_only_new_recordings_and_skips_wake_audio(self):
        make_wav(self.dir / "pipe/1/01_stt-x.wav", 1)
        make_wav(self.dir / "pipe/1/00_wake-x.wav", 1)
        self.assertEqual(bench.init_refs(self.dir), 1)
        (self.dir / "refs.tsv").write_text("pipe/1/01_stt-x.wav\tпривет", "utf-8")
        make_wav(self.dir / "b.wav", 1)
        self.assertEqual(bench.init_refs(self.dir), 1)
        self.assertEqual((self.dir / "refs.tsv").read_text("utf-8"), "pipe/1/01_stt-x.wav\tпривет\nb.wav\t?\n")

    def test_refs(self):
        (self.dir / "refs.tsv").write_text("﻿# c\na.wav\tдом\nb.wav\t-\nc.wav\t?\n", "utf-8")
        self.assertEqual(bench.load_refs(self.dir), [("a.wav", "дом"), ("b.wav", "")])
        (self.dir / "refs.tsv").write_text("a.wav\t\n", "utf-8")
        with self.assertRaisesRegex(ValueError, "refs.tsv:1"):
            bench.load_refs(self.dir)

    def test_wrong_audio_format(self):
        make_wav(self.dir / "a.wav", 1, rate=44100)
        with self.assertRaisesRegex(ValueError, "16 kHz"):
            bench.read_pcm(self.dir / "a.wav")


class EndToEnd(unittest.TestCase):
    def test_two_targets(self):
        servers = [
            socketserver.ThreadingTCPServer(("127.0.0.1", 0), FakeWyoming),
            ThreadingHTTPServer(("127.0.0.1", 0), FakeHaStt),
        ]
        wyoming_port, http_port = (start(s) for s in servers)
        websocket = serve(fake_ha_websocket, "127.0.0.1", 0)
        ws_port = start(websocket)
        for server in servers:
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        self.addCleanup(websocket.shutdown)

        # real HA serves REST and the websocket on one port; here they are two fakes
        real_match = bench.match_intents

        def match(url, *args):
            return real_match(f"http://127.0.0.1:{ws_port}", *args)

        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            for n in (1, 2, 3, 4):
                make_wav(data / f"{n}.wav", n)
            (data / "refs.tsv").write_text("1.wav\tвключи свет\n2.wav\t-\n3.wav\tвключи свет\n4.wav\t-\n", "utf-8")
            env = {"HA_URL": f"http://127.0.0.1:{http_port}/", "HA_TOKEN": "secret"}
            out = io.StringIO()
            with mock.patch.dict(os.environ, env), mock.patch.object(bench, "match_intents", match), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                bench.main([folder, "--target", f"w=wyoming://127.0.0.1:{wyoming_port}", "--target", "h=stt.fake"])
            results = (data / "results.tsv").read_text("utf-8")

        table = {line.split()[0]: line.split()[1:] for line in out.getvalue().splitlines()[2:]}
        # WER, exact, intents, invented, p50, p95, errors
        self.assertEqual(table["w"][:4] + table["w"][6:], ["50.0%", "1/2", "1/2", "1/2", "1"])
        self.assertEqual(table["h"][:4] + table["h"][6:], ["0.0%", "2/2", "2/2", "2/2", "0"])
        self.assertIn("boom", results)


if __name__ == "__main__":
    unittest.main()
