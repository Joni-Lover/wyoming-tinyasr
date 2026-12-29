# Changelog

All notable changes to this app are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the app uses [Semantic Versioning](https://semver.org/).

## [0.2.0] - Unreleased

First release meant for installation from the app repository.

### Added

- Prebuilt, signed images for `aarch64` and `amd64`.
- Translations of the options (English, Russian, Ukrainian), icon and logo.
- AppArmor profile.

### Changed

- **Breaking:** recordings are saved in the `recordings` folder of the app configuration instead of `/share/tinyasr`, and are left out of backups.
- Home Assistant discovery uses the Supervisor Unix socket; the app no longer receives an API token.
- TinyASR updated to the revision licensed under Apache-2.0 (same code and models).

## [0.1.0] - 2026-12-28

Local app, built on the device.
