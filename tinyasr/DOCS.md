# TinyASR

Speech-to-text for Assist with [TinyASR](https://github.com/dkaraush/tinyasr). Audio never leaves your Home Assistant.

## Set up

1. Install and start the app.
2. Under **Settings → Devices & services**, accept the discovered **Wyoming** integration.
3. Under **Settings → Voice assistants**, open an assistant and choose TinyASR as **Speech-to-text**.

The model understands English (`en`), Russian (`ru`) and Ukrainian (`uk`). The language of the assistant is used.

To try it without risk, create a second assistant with TinyASR and select it on one voice satellite only. Going back means selecting the previous assistant again.

## Configuration

Restart the app after changing an option.

| Option | Default | Description |
|---|---|---|
| `beam` | `4` | Search width, 1–8. 1 is faster, higher values are more accurate. |
| `threads` | `3` | CPU cores used for recognition, 1–16. Leave one for the rest of the system. |
| `log_text` | `false` | Write the recognized text to the app log. |
| `save_audio` | `false` | Keep the voice requests as WAV files. |
| `save_limit` | `500` | Number of recordings to keep. Older ones are deleted. |

The log always shows the length of each request and the time it took to recognize it.

## Privacy and recordings

Nothing is stored by default. With `save_audio`, recordings are written to the `recordings` folder of the app configuration, reachable with the File editor or Samba share apps under `app_configs/…_tinyasr/recordings`. They contain your voice and everything heard around it. They are **not** included in backups of the app.

The text in the app log (`log_text`) is visible to every administrator of your Home Assistant.

## Performance

On a Raspberry Pi 5 with the default options, a phrase of 2–3 seconds was recognized in 0.07–0.17 seconds, and the idle app used about 85 MB of memory. This is a first observation, not a benchmark.

## Troubleshooting

- **The integration is not discovered.** Add the **Wyoming Protocol** integration by hand. The host name and port `10300` are needed; the host name is on the app's information page.
- **Recognition fails with "unsupported language".** The assistant uses a language other than English, Russian or Ukrainian.
- **Words are often wrong.** Try `beam: 8`. Far-field microphones are the weak spot of this model; see the [benchmark](https://github.com/Joni-Lover/wyoming-tinyasr/blob/main/docs/BENCHMARK.md).

## Support

Open an [issue](https://github.com/Joni-Lover/wyoming-tinyasr/issues) and include the app log. Problems with the model itself belong to [TinyASR](https://github.com/dkaraush/tinyasr/issues).

## License

The app is licensed under GPL-3.0. It includes TinyASR (Apache-2.0) and the Silero VAD model (MIT).
