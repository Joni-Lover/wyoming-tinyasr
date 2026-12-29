# Speech-to-text benchmark

`bench.py` runs the same recordings through several speech-to-text engines and compares the results. It needs [uv](https://docs.astral.sh/uv/). Results for this app are in [docs/BENCHMARK.md](../docs/BENCHMARK.md).

## Public datasets

```sh
python -I bench/fetch_data.py
```

Needs Python 3.12+. Only single recordings are downloaded, not whole archives, into `data/public/`; running it again fetches what is missing. All three sets are Russian.

| Set | Content | Source and license | Caveat |
|---|---|---|---|
| `massive` | 233 assistant commands (smart home, music, alarms, time, weather) read by crowd workers on their own devices | [Speech-MASSIVE](https://huggingface.co/datasets/FBK-MT/Speech-MASSIVE), ru-RU, validation; CC BY-NC-SA 4.0 | non-commercial use only; resampled from 48 to 16 kHz |
| `golos` | 200 commands to a smart device, far-field microphone | [Golos](https://github.com/salute-developers/golos) farfield, test ([copy on Hugging Face](https://huggingface.co/datasets/bond005/sberdevices_golos_100h_farfield)); [Sber license](https://github.com/salute-developers/golos/blob/master/license/en_us.pdf) | part of GigaAM's training data, so it favors GigaAM; recordings are quiet (median peak about −36 dB) and used unchanged |
| `noise` | 12 recordings: household noise without speech, silence, faint hiss | [MS-SNSD](https://github.com/microsoft/MS-SNSD) `noise_test`, MIT; silence and hiss are generated | no television or music |

The reference texts are already filled in. Run one set at a time:

```sh
uv run bench/bench.py data/public/massive --target tinyasr=wyoming://127.0.0.1:10301
```

Do not commit or redistribute the datasets.

## Both engines on one computer

GigaAM from the image of the Whisper app and this app, both in Docker, without Home Assistant. About 2 GB is downloaded.

```sh
docker compose -f bench/local/compose.yaml up -d --build
```

GigaAM downloads its model on the first start and loads it on every start. Wait for the `Ready` line, or all of its requests fail:

```sh
docker compose -f bench/local/compose.yaml logs gigaam
```

Then, for every set:

```sh
uv run bench/bench.py data/public/massive --target gigaam=wyoming://127.0.0.1:10300 --target tinyasr=wyoming://127.0.0.1:10301 --timeout 300
```

```sh
docker compose -f bench/local/compose.yaml down
```

Do not compare latency this way: GigaAM uses every core, TinyASR three.

## Your own recordings

The most useful comparison uses your microphones, rooms and device names.

1. Home Assistant can keep the audio of every pipeline run. Add to `configuration.yaml` and restart:

   ```yaml
   assist_pipeline:
     debug_recording_dir: /share/assist_pipeline
   ```

   Say 50–100 phrases to the devices you normally use, and include silence, television and music. Copy `/share/assist_pipeline` to `data/set1`, then **remove the setting**, or Home Assistant keeps recording.

2. Create the reference file:

   ```sh
   uv run bench/bench.py data/set1 --init
   ```

   `data/set1/refs.tsv` gets one line per recording. Replace `?` with what was actually said:

   | Value | Meaning |
   |---|---|
   | text | what was said; keep the tab before it |
   | `-` | nobody talks to the assistant; the right answer is empty |
   | `?` | not filled in yet; the recording is skipped |

   `--init` can be repeated: it only adds new files. Wake word recordings (`00_wake…`) are left out.

3. To use Home Assistant entities as targets, set `HA_URL` and a long-lived access token in `HA_TOKEN`. The token gives full access, so keep it out of files and delete it afterwards.

4. Run:

   ```sh
   uv run bench/bench.py data/set1 --target current=stt.faster_whisper --target tinyasr=stt.tinyasr
   ```

A target is either `name=stt.<entity>` (speech-to-text already connected to Home Assistant) or `name=wyoming://host:port` (any Wyoming server).

`data/` is ignored by git. Never commit recordings or results.

## Reading the table

| Column | Meaning |
|---|---|
| `WER` | word error rate; case, punctuation and "ё" are ignored |
| `exact` | phrases without a single wrong word |
| `intents` | commands Home Assistant would execute the same way as for the reference text |
| `invented` | "quiet" recordings on which the engine made something up |
| `p50 s`, `p95 s` | latency, median and 95th percentile |
| `errors` | failed requests; they count as an empty answer |

Per-recording results are in `results.tsv` next to the recordings.

## Limits

- `intents` only counts phrases whose reference text the local Home Assistant agent understands; the denominator shows how many. Nothing is executed.
- WER penalizes different spellings of numbers ("five" and "5").
- Latency of `stt.*` targets includes sending the audio, of `wyoming://` targets only the wait after it. Compare targets of one kind.
- Audio is sent at once, not at speaking speed, so streaming engines get no head start.
- Memory is not measured.

## Tests of the benchmark itself

```sh
uv run --no-project --with websockets python -m unittest discover -s bench
```
