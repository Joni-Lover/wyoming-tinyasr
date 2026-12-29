# Contributing

Thank you for helping. Open an issue before a larger change, so that the direction can be agreed first.

## Layout

| Path | Content |
|---|---|
| `repository.yaml` | what makes this repository an app repository |
| `tinyasr/` | the app: server, model catalog, image, configuration, user documentation |
| `tests/` | protocol tests of the server with a fake recognizer |
| `bench/` | accuracy and latency benchmark for speech-to-text engines |
| `docs/` | architecture and benchmark results |

## Tests

Python 3.13:

```sh
pip install -r tinyasr/requirements.txt websockets
python -m unittest discover -s tests
python -m unittest discover -s bench
```

The Unix socket test is skipped on Windows. Changes that can affect recognition are checked with the [benchmark](bench/README.md).

## Updating TinyASR

The commit appears in `tinyasr/Dockerfile` and `tinyasr/catalog.py`. The catalog also holds the checksum of every model at that commit, which this prints:

```sh
gh api "repos/dkaraush/tinyasr/contents/models?ref=<commit>" --jq '.[] | select(.name | endswith(".tzf.gz")) | "\"\(.name | rtrimstr(".tzf.gz"))\": \"\(.sha)\","'
```

A new or removed model also changes the list in `tinyasr/config.yaml`. Run the benchmark afterwards.

## Trying your change on Home Assistant

1. Remove the `image:` line from `tinyasr/config.yaml`, so that the image is built on the device.
2. Copy `tinyasr/` to the `local_apps` folder of your Home Assistant.
3. Reload the app store and install the app from the local repository.

Do not commit the removed line.

## Pull requests

- One topic per pull request.
- Describe user-visible changes in `tinyasr/CHANGELOG.md`.
- Describe new options in every file of `tinyasr/translations/` and in `tinyasr/DOCS.md`.
- Never commit voice recordings, tokens or passwords.

Contributions are licensed under [GPL-3.0](LICENSE).

## Releasing

1. Set `version` in `tinyasr/config.yaml` and date the entry in `tinyasr/CHANGELOG.md`.
2. Publish a GitHub release with the tag `v<version>`. The release workflow builds, signs and pushes the images.

Users are offered the new version as soon as it is on the default branch, so publish the release right after merging the version change.

After the very first release, make the three container packages public (`wyoming-tinyasr`, `amd64-wyoming-tinyasr`, `aarch64-wyoming-tinyasr`), or Home Assistant cannot download them.
