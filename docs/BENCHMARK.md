# Benchmark: TinyASR and GigaAM, Russian

Measured on 2026-12-28; the TinyASR rows were repeated with the same word error rates on 2026-12-29, on the image of version 0.2.0. **GigaAM is more accurate, especially with a far-field microphone. TinyASR needs far less memory and time.**

## Setup

| | GigaAM | TinyASR |
|---|---|---|
| Run as | the `app-whisper:3.10.0` image, `wyoming-faster-whisper` 3.13.0, `onnx-asr` 0.13.0, the app's arguments | this app's image, 3 threads, beam 4 |
| Model | `gigaam-v2-rnnt`, not quantized | `en-ru-uk` INT4, language `ru` |

Host: AMD Ryzen 7 8845HS, Docker. The datasets and commands are described in [bench/README.md](../bench/README.md).

## Results

| Dataset | Engine | Word error rate | Exact phrases | p50 / p95 |
|---|---|---|---|---|
| `massive`, 233 assistant commands | GigaAM | 2.7 % | 208/233 (89 %) | 0.23 / 0.47 s |
| | TinyASR | 6.9 % | 184/233 (79 %) | 0.05 / 0.10 s |
| `golos`, 200 commands, far-field | GigaAM | 9.5 % | 149/200 (75 %) | 0.19 / 0.33 s |
| | TinyASR | 22.6 % | 90/200 (45 %) | 0.05 / 0.09 s |

Noise and silence (12 recordings): neither engine invented text. Container memory after the runs: GigaAM 1.66 GiB, TinyASR about 100 MiB.

In that earlier run, the difference in word error rate (95 % bootstrap interval) was +4.2 points [+2.6; +5.8] on `massive` and +13.5 points [+9.3; +18.1] on `golos`.

## Checked for artefacts (earlier run)

- **Numbers.** TinyASR writes "13" where the reference spells the word, which counts as an error. Without phrases containing digits or Latin letters, `massive` gives 1.2 % against 3.5 %.
- **Wake words.** `golos` recordings often start with a wake word, which Home Assistant does not send to speech-to-text. Without them, exact phrases are 83 % against 52 %.
- **Volume.** `golos` is very quiet. Amplified to a −6 dB peak: 5.0 % for GigaAM and 20.7 % for TinyASR.

## Limits

- `golos` is part of GigaAM's training data, so the gap on it is overstated by an unknown amount.
- PC only: latency figures say nothing about a Raspberry Pi.
- Russian only. English and Ukrainian were not measured.
- Real rooms, microphones, device names and Home Assistant intents were not tested.

## aarch64 and Raspberry Pi 5

The `aarch64` image under QEMU emulating a Cortex-A76 gave the same 6.9 % and 184/233 on `massive`. System libraries, not the code, cause small differences between base images: the TinyASR library was bit-identical, while 8 of 200 `golos` texts differed between Debian bookworm and trixie.

On a real Raspberry Pi 5, three phrases of 2–3 s were recognized in 0.07–0.17 s, and the idle app used 84 MB.
