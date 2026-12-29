# Changelog

All notable changes to this app are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the app uses [Semantic Versioning](https://semver.org/).

## [0.2.0] - Unreleased

First release meant for installation from the app repository.

### Added

- Prebuilt, signed images for `aarch64` and `amd64`.
- Translations of the options (English, Russian, Ukrainian), icon and logo.
- AppArmor profile.
- Models for other languages, chosen in the `models` option and downloaded on demand, with a checksum.
- `hints`: words to favour, such as device and room names.
- `end_of_turn` (experimental, off by default): answer as soon as TinyASR hears that the command is finished.

### Changed

- Fewer errors in quiet and far-field speech: quiet recordings are made louder and silence is added around them before recognition (Russian benchmark, far-field: 22.6 % → 17.0 % word error rate).
- **Breaking:** recordings are saved in the `recordings` folder of the app configuration instead of `/share/tinyasr`, and are left out of backups.
- Home Assistant discovery uses the Supervisor Unix socket; the app no longer receives an API token.
- TinyASR updated to the revision licensed under Apache-2.0 (same code and models).

## [0.1.0] - 2026-12-28

Local app, built on the device.
