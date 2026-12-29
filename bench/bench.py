# /// script
# requires-python = ">=3.11"
# dependencies = ["websockets"]
# ///
"""Compare speech-to-text engines on the same recordings. Usage: see README.md next to this file."""

import argparse
import csv
import json
import math
import os
import re
import socket
import sys
import time
import urllib.parse
import urllib.request
import wave
from pathlib import Path

REFS = "refs.tsv"
RESULTS = "results.tsv"
UNFILLED = "?"  # in refs.tsv: not transcribed yet, skipped
SILENCE = "-"  # in refs.tsv: nobody speaks to the assistant, the right answer is empty


def read_pcm(path: Path) -> bytes:
    with wave.open(str(path), "rb") as w:
        fmt = (w.getframerate(), w.getsampwidth(), w.getnchannels())
        if fmt != (16000, 2, 1):
            raise ValueError(f"{path}: need 16 kHz 16-bit mono, got rate/width/channels {fmt}")
        return w.readframes(w.getnframes())


def init_refs(dataset: Path) -> int:
    """Add the recordings not yet listed in refs.tsv. Returns how many were added."""
    refs = dataset / REFS
    old = refs.read_text("utf-8-sig") if refs.exists() else ""
    listed = {line.split("\t")[0] for line in old.splitlines()}
    new = [
        name
        for name in sorted(p.relative_to(dataset).as_posix() for p in dataset.rglob("*.wav"))
        if name not in listed and not Path(name).name.startswith("00_wake")
    ]
    if old and not old.endswith("\n"):
        old += "\n"
    refs.write_text(old + "".join(f"{name}\t{UNFILLED}\n" for name in new), "utf-8")
    return len(new)


def load_refs(dataset: Path) -> list[tuple[str, str]]:
    """(file, reference text) pairs; silence has an empty reference."""
    pairs = []
    for number, line in enumerate((dataset / REFS).read_text("utf-8-sig").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        name, _, text = line.partition("\t")
        text = text.strip()
        if not text:
            raise ValueError(f"{REFS}:{number}: no text (write {SILENCE} for silence, {UNFILLED} to skip)")
        if text != UNFILLED:
            pairs.append((name, "" if text == SILENCE else text))
    return pairs


def _send(stream, kind: str, data: dict | None = None, payload: bytes = b"") -> None:
    header: dict = {"type": kind}
    body = json.dumps(data, ensure_ascii=False).encode() if data else b""
    if body:
        header["data_length"] = len(body)
    if payload:
        header["payload_length"] = len(payload)
    stream.write(json.dumps(header).encode() + b"\n" + body + payload)


def _receive(stream) -> tuple[str, dict]:
    line = stream.readline()
    if not line:
        raise ConnectionError("server closed the connection")
    header = json.loads(line)
    data = header.get("data") or {}
    if length := header.get("data_length"):
        data.update(json.loads(stream.read(length)))
    if length := header.get("payload_length"):
        stream.read(length)
    return header["type"], data


def transcribe_wyoming(host: str, port: int, pcm: bytes, lang: str, timeout: float) -> tuple[str, float]:
    """(text, seconds from the end of the audio to the text)."""
    audio = {"rate": 16000, "width": 2, "channels": 1}
    with socket.create_connection((host, port), timeout) as sock, sock.makefile("rwb") as stream:
        _send(stream, "transcribe", {"language": lang})
        _send(stream, "audio-start", audio)
        for i in range(0, len(pcm), 3200):  # 100 ms
            _send(stream, "audio-chunk", audio, pcm[i : i + 3200])
        _send(stream, "audio-stop")
        stream.flush()
        start = time.perf_counter()
        while True:
            kind, data = _receive(stream)
            if kind == "transcript":
                return data.get("text", ""), time.perf_counter() - start
            if kind == "error":
                raise RuntimeError(data.get("text", "server error"))


def transcribe_ha(url: str, token: str, entity: str, pcm: bytes, lang: str, timeout: float) -> tuple[str, float]:
    """(text, seconds for the whole request). Runs an HA speech-to-text entity; HA takes raw PCM."""
    request = urllib.request.Request(
        f"{url}/api/stt/{entity}",
        data=pcm,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "audio/wav",
            "X-Speech-Content": f"format=wav; codec=pcm; sample_rate=16000; bit_rate=16; channel=1; language={lang}",
        },
    )
    start = time.perf_counter()
    with urllib.request.urlopen(request, timeout=timeout) as response:
        result = json.load(response)
    seconds = time.perf_counter() - start
    if result["result"] != "success":
        raise RuntimeError("Home Assistant reports a recognition error")
    return result["text"] or "", seconds


def make_transcriber(spec: str, url: str, token: str, lang: str, timeout: float):
    if spec.startswith("wyoming://"):
        address = urllib.parse.urlsplit(spec)
        if not address.hostname or not address.port:
            raise ValueError(f"{spec}: expected wyoming://host:port")
        return lambda pcm: transcribe_wyoming(address.hostname, address.port, pcm, lang, timeout)
    if spec.startswith("stt."):
        if not (url and token):
            raise ValueError(f"{spec}: set HA_URL and HA_TOKEN")
        return lambda pcm: transcribe_ha(url, token, spec, pcm, lang, timeout)
    raise ValueError(f"{spec}: expected stt.<entity> or wyoming://host:port")


def match_intents(url: str, token: str, sentences: list[str], lang: str) -> list:
    """What HA's built-in agent would do with each sentence. Nothing is executed."""
    from websockets.sync.client import connect

    with connect(url.replace("http", "ws", 1) + "/api/websocket", max_size=None) as ws:
        ws.recv()  # auth_required
        ws.send(json.dumps({"type": "auth", "access_token": token}))
        if json.loads(ws.recv())["type"] != "auth_ok":
            raise RuntimeError("Home Assistant rejected HA_TOKEN")
        ws.send(json.dumps({"id": 1, "type": "conversation/agent/homeassistant/debug",
                            "sentences": sentences, "language": lang}))
        reply = json.loads(ws.recv())
        if not reply.get("success"):
            raise RuntimeError(f"intent check failed: {reply.get('error')}")
        return reply["result"]["results"]


def signature(result: dict | None):
    """What a sentence would do, comparable between transcripts; None if HA does not understand it."""
    if not result or not result.get("match"):
        return None
    if "intent" not in result:  # a sentence trigger of an automation
        return ("trigger", result.get("sentence_template"))
    values = sorted((key, str(slot["value"])) for key, slot in result.get("details", {}).items())
    return (result["intent"]["name"], tuple(values), tuple(sorted(result.get("targets", {}))))


def words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower().replace("ё", "е"))


def edit_distance(a: list[str], b: list[str]) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        previous, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (x != y))
    return row[-1]


def percentile(values: list[float], p: int) -> float:
    ordered = sorted(values)
    return ordered[math.ceil(p * len(ordered) / 100) - 1]


def summarize(refs: list[str], runs: list[dict], expected: list, actual: list) -> dict:
    """refs, runs ({text, seconds, error}), expected and actual signatures are parallel lists."""
    errors = sum(1 for r in runs if r["error"])
    spoken = [(words(ref), words(run["text"])) for ref, run in zip(refs, runs) if ref]
    total = sum(len(ref) for ref, _ in spoken)
    understood = [(e, a) for e, a in zip(expected, actual) if e is not None]
    silent = [run for ref, run in zip(refs, runs) if not ref and not run["error"]]
    seconds = [run["seconds"] for run in runs if not run["error"]]
    return {
        "WER": f"{100 * sum(edit_distance(r, h) for r, h in spoken) / total:.1f}%" if total else "-",
        "exact": f"{sum(r == h for r, h in spoken)}/{len(spoken)}" if spoken else "-",
        "intents": f"{sum(e == a for e, a in understood)}/{len(understood)}" if understood else "-",
        "invented": f"{sum(bool(words(r['text'])) for r in silent)}/{len(silent)}" if silent else "-",
        "p50 s": f"{percentile(seconds, 50):.2f}" if seconds else "-",
        "p95 s": f"{percentile(seconds, 95):.2f}" if seconds else "-",
        "errors": str(errors),
    }


def format_table(summaries: dict[str, dict]) -> str:
    rows = [["target", *next(iter(summaries.values()))]]
    rows += [[name, *summary.values()] for name, summary in summaries.items()]
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    return "\n".join("  ".join(cell.ljust(w) for cell, w in zip(row, widths)).rstrip() for row in rows)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path, help="folder with WAV files and refs.tsv")
    parser.add_argument("--init", action="store_true", help="list new recordings in refs.tsv and exit")
    parser.add_argument("--target", action="append", default=[], metavar="NAME=SPEC",
                        help="SPEC: stt.<entity> or wyoming://host:port; repeat to compare")
    parser.add_argument("--lang", default="ru")
    parser.add_argument("--timeout", type=float, default=60)
    args = parser.parse_args(argv)

    if args.init:
        print(f"added {init_refs(args.dataset)} recordings to {args.dataset / REFS}")
        return
    if not args.target:
        parser.error("give at least one --target")

    url, token = os.environ.get("HA_URL", "").rstrip("/"), os.environ.get("HA_TOKEN", "")
    targets = {}
    for item in args.target:
        name, equals, spec = item.partition("=")
        if not equals:
            parser.error(f"--target {item}: expected NAME=SPEC")
        targets[name] = make_transcriber(spec, url, token, args.lang, args.timeout)

    pairs = load_refs(args.dataset)
    if not pairs:
        parser.error(f"nothing to run: fill in {args.dataset / REFS}")
    refs = [text for _, text in pairs]
    audio = [read_pcm(args.dataset / name) for name, _ in pairs]

    # asked before the long run, so a wrong token fails at once
    expected = [None] * len(refs)
    if url and token:
        expected = [signature(r) for r in match_intents(url, token, refs, args.lang)]
    else:
        print("HA_URL / HA_TOKEN not set: intents are not checked", file=sys.stderr)

    runs, actual = {}, {}
    for name, transcribe in targets.items():
        try:
            transcribe(audio[0])  # warm up: the first request may load the model
        except Exception:
            pass  # counted below, where the same file runs again
        runs[name] = []
        for i, pcm in enumerate(audio, 1):
            print(f"\r{name}: {i}/{len(audio)}", end="", file=sys.stderr, flush=True)
            try:
                text, seconds = transcribe(pcm)
                runs[name].append({"text": text, "seconds": seconds, "error": ""})
            except Exception as error:
                runs[name].append({"text": "", "seconds": 0.0, "error": str(error) or type(error).__name__})
        print(file=sys.stderr)
        actual[name] = [None] * len(refs)
        if url and token:
            texts = [run["text"] for run in runs[name]]
            actual[name] = [signature(r) for r in match_intents(url, token, texts, args.lang)]

    with open(args.dataset / RESULTS, "w", encoding="utf-8", newline="") as f:
        out = csv.writer(f, delimiter="\t")
        out.writerow(["file", "reference", *(f"{n} {c}" for n in targets for c in ("text", "seconds", "intent", "error"))])
        for i, (file, ref) in enumerate(pairs):
            row = [file, ref or SILENCE]
            for name in targets:
                run = runs[name][i]
                verdict = "" if expected[i] is None else "ok" if actual[name][i] == expected[i] else "fail"
                row += [run["text"], f"{run['seconds']:.3f}", verdict, run["error"]]
            out.writerow(row)

    print(f"{len(pairs)} recordings, details in {args.dataset / RESULTS}")
    print(format_table({name: summarize(refs, runs[name], expected, actual[name]) for name in targets}))


if __name__ == "__main__":
    main()
