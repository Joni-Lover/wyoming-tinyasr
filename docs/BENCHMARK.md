# Benchmark: TinyASR and GigaAM, Russian

GigaAM was measured on 2026-12-28, TinyASR on 2026-12-29 on the image of version 0.2.0, which [prepares the audio](#preparing-the-audio) first. **GigaAM is more accurate, especially with a far-field microphone. TinyASR needs far less memory and time.**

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
| | TinyASR | 6.3 % | 185/233 (79 %) | 0.05 / 0.10 s |
| `golos`, 200 commands, far-field | GigaAM | 9.5 % | 149/200 (75 %) | 0.19 / 0.33 s |
| | TinyASR | 17.0 % | 110/200 (55 %) | 0.04 / 0.08 s |

Noise and silence (12 recordings): neither engine invented text. Container memory after the runs: GigaAM 1.66 GiB, TinyASR about 100 MiB.

Without the preparation, TinyASR had 6.9 % on `massive` and 22.6 % on `golos`; the difference from GigaAM (95 % bootstrap interval) was then +4.2 points [+2.6; +5.8] and +13.5 points [+9.3; +18.1].

## Preparing the audio

Before recognition the app makes a quiet recording louder, up to a peak of 0.3 of full scale, and adds 0.3 s of silence before and after it. Loud recordings keep their level. The values were chosen on every other recording of `massive` and `golos` and checked on the rest:

| Word error rate | `massive` | `golos` |
|---|---|---|
| half used to choose: without → with | 6.88 → 6.32 % | 24.57 → 18.25 % |
| other half: without → with | 6.92 → 6.36 % | 20.85 → 15.47 % |

Faint noise (the noise recordings at 1 % and 0.1 % of their volume) and pure silence still gave no text. GigaAM, as the Whisper app runs it, gets no such preparation, and would gain from amplification too: see below. A satellite that already amplifies its microphone will gain less than `golos` suggests.

## End of a command

The `end_of_turn` option asks TinyASR's end-of-turn head while the audio arrives (greedy, low-CPU live session; a text must already be there). Measured on the recordings above followed by 2.5 s of digital silence, against a fixed pause of 0.7 s after the last loud sound:

| | `massive` | `golos` |
|---|---|---|
| ended by TinyASR before the audio ran out | 216/233 | 174/200 |
| commands cut short | 3 (1.3 %) | 3 (1.5 %) |
| median time saved | 0.10 s | 0.08 s |

Accepting only a probability above 0.9 instead of 0.5 cut nothing short, but then it ended 97 and 21 commands, so the option keeps the library's own 0.5. Real rooms are not silent, and Home Assistant measures its pause differently: treat the figures as a guide.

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

Without the preparation, the `aarch64` image under QEMU emulating a Cortex-A76 gave the same 6.9 % and 184/233 on `massive` as the `amd64` one. System libraries, not the code, cause small differences between base images: the TinyASR library was bit-identical, while 8 of 200 `golos` texts differed between Debian bookworm and trixie.

On a real Raspberry Pi 5, three phrases of 2–3 s were recognized in 0.07–0.17 s, and the idle app used 84 MB.
