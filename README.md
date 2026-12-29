# TinyASR for Home Assistant

[![CI](https://github.com/Joni-Lover/wyoming-tinyasr/actions/workflows/ci.yaml/badge.svg)](https://github.com/Joni-Lover/wyoming-tinyasr/actions/workflows/ci.yaml)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)

**English** · [Русский](README.ru.md)

A Home Assistant app (formerly "add-on") that gives [Assist](https://www.home-assistant.io/voice_control/) local speech-to-text with [TinyASR](https://github.com/dkaraush/tinyasr) over the [Wyoming protocol](https://github.com/OHF-Voice/wyoming). It is small and fast, understands **English, Russian and Ukrainian** out of the box, and downloads models for many other languages on demand.

> **Status: experimental.** It runs on a Raspberry Pi 5, but has had little real-world use yet.

## Is it for you?

| | TinyASR (this app) | GigaAM in the Whisper app |
|---|---|---|
| Memory on a Raspberry Pi 5 | about 85 MB idle | about 1.6 GB |
| Russian commands, close microphone (word error rate) | 6.3 % | 2.7 % |
| Russian commands, far-field microphone (word error rate) | 17.0 % | 9.5 % |

Choose it when memory matters more than the last percent of accuracy. If your satellites hear you from across the room and you have memory to spare, a larger model will serve you better. The accuracy figures are for Russian only, measured on a PC; see [the benchmark](docs/BENCHMARK.md) for the method and its limits.

## Installation

You need Home Assistant OS (or a supervised installation) on `aarch64` or `amd64`.

1. Add this repository to your app store:

   [![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJoni-Lover%2Fwyoming-tinyasr)

   Or go to **Settings → Apps → Install app**, open the **⋮** menu → **Repositories** and add `https://github.com/Joni-Lover/wyoming-tinyasr`.
2. Install **TinyASR** and start it.
3. Accept the discovered **Wyoming** integration under **Settings → Devices & services**.
4. Under **Settings → Voice assistants**, choose TinyASR as the speech-to-text of your assistant.

Options, recordings and troubleshooting are described in [the app documentation](tinyasr/DOCS.md).

## Contributing

Bug reports and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems [privately](SECURITY.md). How the app works is described in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## License and credits

The code of this repository is licensed under [GPL-3.0](LICENSE). The app image includes:

| Component | License |
|---|---|
| [TinyASR](https://github.com/dkaraush/tinyasr) by dkaraush, with its models (`en-ru-uk` in the image, the others downloaded on demand; trained primarily on [YODAS](https://huggingface.co/datasets/espnet/yodas3), CC BY 3.0) | Apache-2.0 |
| [Silero VAD](https://github.com/snakers4/silero-vad) | MIT |
| [wyoming](https://github.com/OHF-Voice/wyoming) | MIT |

This project is not affiliated with Home Assistant, the Open Home Foundation or the authors of TinyASR.
