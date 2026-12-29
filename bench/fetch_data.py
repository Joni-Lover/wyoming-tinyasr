"""Download public recordings for bench.py into data/public/<set>/. Python 3.12+, no packages. See README.md."""

import array
import io
import json
import math
import random
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "data" / "public"
API = "https://datasets-server.huggingface.co"
NOISE_URL = "https://raw.githubusercontent.com/microsoft/MS-SNSD/fe61c4ba0d9ac8dd7e23d719cc79f8947e1dc742/noise_test/"
# only noise without speech: transcribing a neighbour's words would not be inventing them
NOISE = ["AirConditioner_1", "AirConditioner_2", "CopyMachine_1", "CopyMachine_2", "Munching_1", "Munching_2",
         "ShuttingDoor_1", "ShuttingDoor_2", "Typing_1", "VacuumCleaner_1"]
# Speech-MASSIVE scenarios and how many recordings to take (None: all)
SCENARIOS = {"iot": None, "play": 30, "alarm": 30, "datetime": 30, "weather": 30}
GOLOS_COUNT = 200
RATE = 16000


def get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "wyoming-tinyasr-bench"})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code != 429 and error.code < 500 or attempt == 5:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 5:
                raise
        time.sleep(5 * 2**attempt)


def api(endpoint: str, **params) -> dict:
    return json.loads(get(f"{API}/{endpoint}?{urllib.parse.urlencode(params)}"))


def lowpass(taps: int = 129, cutoff: float = 7400 / 48000) -> list[float]:
    """Windowed-sinc filter for going from 48 kHz down to 16 kHz without aliasing."""
    half = taps // 2
    values = [
        (2 * cutoff if n == 0 else math.sin(2 * math.pi * cutoff * n) / (math.pi * n))
        * (0.54 + 0.46 * math.cos(math.pi * n / half))
        for n in range(-half, half + 1)
    ]
    total = sum(values)
    return [v / total for v in values]


FILTER = lowpass()


def to_16k(samples: array.array, rate: int) -> array.array:
    if rate == RATE:
        return samples
    if rate != 3 * RATE:
        raise ValueError(f"unexpected sample rate {rate}")
    half = len(FILTER) // 2
    padded = [0] * half + samples.tolist() + [0] * half
    return array.array("h", (
        max(-32768, min(32767, round(math.sumprod(FILTER, padded[i : i + len(FILTER)]))))
        for i in range(0, len(samples), 3)
    ))


def write_wav(path: Path, samples: array.array) -> None:
    part = path.with_suffix(".part")
    with wave.open(str(part), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(samples.tobytes())
    part.replace(path)  # an interrupted run leaves no half-written recording


def save(path: Path, url: str, seconds: float | None = None) -> None:
    if path.exists():
        return
    with wave.open(io.BytesIO(get(url))) as w:
        if (w.getnchannels(), w.getsampwidth()) != (1, 2):
            raise ValueError(f"{path.name}: expected 16-bit mono")
        rate = w.getframerate()
        frames = w.readframes(int(seconds * rate) if seconds else w.getnframes())
    write_wav(path, to_16k(array.array("h", frames), rate))


def write_refs(folder: Path, refs: list[tuple[str, str]]) -> None:
    text = "".join(f"{name}\t{' '.join(ref.split())}\n" for name, ref in refs)
    (folder / "refs.tsv").write_text(text, "utf-8")
    print(f"{folder}: {len(refs)} recordings")


def fetch_massive(folder: Path) -> None:
    """Commands to a voice assistant, read by crowd workers on their own devices."""
    refs = []
    for scenario, limit in SCENARIOS.items():
        taken, offset, total = 0, 0, 1
        while offset < total and taken != limit:
            page = api("filter", dataset="FBK-MT/Speech-MASSIVE", config="ru-RU", split="validation",
                       where=f"\"scenario_str\"='{scenario}'", offset=offset, length=100)
            total, offset = page["num_rows_total"], offset + 100
            for item in page["rows"]:
                row = item["row"]
                if taken == limit or not row["is_validated"] or row["is_transcript_reported"]:
                    continue
                name = f"{scenario}-{int(row['id']):05d}.wav"
                save(folder / name, row["audio"][0]["src"])
                refs.append((name, row["utt"]))
                taken += 1
        print(f"  {scenario}: {taken}")
    write_refs(folder, refs)


def fetch_golos(folder: Path) -> None:
    """Far-field commands to a smart device; blocks of ten spread evenly over the test split."""
    refs, block = [], 10
    blocks = GOLOS_COUNT // block
    total = 1916
    for n in range(blocks):
        offset = n * total // blocks
        page = api("rows", dataset="bond005/sberdevices_golos_100h_farfield", config="default", split="test",
                   offset=offset, length=block)
        for index, item in enumerate(page["rows"], offset):
            row = item["row"]
            if not row["transcription"].strip():
                continue
            name = f"{index:04d}.wav"
            save(folder / name, row["audio"][0]["src"])
            refs.append((name, row["transcription"]))
        print(f"  {n + 1}/{blocks}")
    write_refs(folder, refs)


def fetch_noise(folder: Path) -> None:
    """Recordings where nobody speaks: any text recognized in them is invented."""
    for name in NOISE:
        save(folder / f"{name}.wav", f"{NOISE_URL}{name}.wav", seconds=10)
    write_wav(folder / "silence.wav", array.array("h", bytes(RATE * 2 * 3)))
    rng = random.Random(0)
    write_wav(folder / "hiss.wav", array.array("h", (rng.randint(-60, 60) for _ in range(RATE * 3))))
    write_refs(folder, [(f"{name}.wav", "-") for name in [*NOISE, "silence", "hiss"]])


def main() -> None:
    for name, fetch in (("massive", fetch_massive), ("golos", fetch_golos), ("noise", fetch_noise)):
        folder = ROOT / name
        folder.mkdir(parents=True, exist_ok=True)
        fetch(folder)


if __name__ == "__main__":
    main()
