# TinyASR

Speech-to-text for Assist with [TinyASR](https://github.com/dkaraush/tinyasr). Audio never leaves your Home Assistant.

## Set up

1. Install and start the app.
2. Under **Settings → Devices & services**, accept the discovered **Wyoming** integration.
3. Under **Settings → Voice assistants**, open an assistant and choose TinyASR as **Speech-to-text**.

Out of the box the app understands English (`en`), Russian (`ru`) and Ukrainian (`uk`). The language of the assistant is used.

## Other languages

Choose one or more models in the `models` option and restart the app. A model is named after its language codes: `fr-de` is French and German. `en-ru-uk` is part of the app; every other model is downloaded once from the TinyASR repository (30–40 MB), checked against a checksum and kept in the app data, outside backups.

`am`, `ar`, `be`, `bg-sr-hr-bs-sl-mk`, `bn`, `el`, `en-es-it-pt`, `en-fa`, `en-km`, `en-ru-uk`, `fa`, `fr-de`, `gu-bn-pa-si-or-as`, `he`, `hi-mr-ur`, `hu-fi-et`, `id-ms`, `ja`, `ka-hy`, `kk-ky`, `ko`, `ku`, `lt-lv`, `mn`, `my`, `nl-sv-no-da-is-af`, `pl-cs-sk`, `ro-sq`, `ta-te-kn-ml`, `tg`, `th-lo`, `tk`, `tr-az`, `tt-ba`, `uz`, `vi`, `yue`, `zh`

After adding a language, reload the **Wyoming** integration of the app under **Settings → Devices & services**, so that Home Assistant learns about it. If two chosen models have the same language, the first one in the list is used.

Accuracy differs a lot between languages: see the [figures of TinyASR](https://dkaraush.github.io/tinyasr/benchmark.html). Only Russian has been measured with this app.

To try it without risk, create a second assistant with TinyASR and select it on one voice satellite only. Going back means selecting the previous assistant again.

## Configuration

Restart the app after changing an option.

| Option | Default | Description |
|---|---|---|
| `models` | `en-ru-uk` | The speech models to use, see [Other languages](#other-languages). |
| `hints` | empty | Words to favour, see [Words to favour](#words-to-favour). |
| `end_of_turn` | `false` | Answer before the pause, see [End of a command](#end-of-a-command). |
| `beam` | `4` | Search width, 1–8. 1 is faster, higher values are more accurate. |
| `threads` | `3` | CPU cores used for recognition, 1–16. Leave one for the rest of the system. |
| `log_text` | `false` | Write the recognized text to the app log. |
| `save_audio` | `false` | Keep the voice requests as WAV files. |
| `save_limit` | `500` | Number of recordings to keep. Older ones are deleted. |

The log always shows the length of each request and the time it took to recognize it.

## Words to favour

If a device or room name is often recognized wrong, add it to `hints`, in the language you speak. Expect a modest gain: in a test with 20 names, 4 more of 60 commands had the name right. The word is favoured in the form you write it, which in inflected languages can put a wrong ending on it (Russian «у Ксюша» instead of «у Ксюши»). The model uses at most 32 words, so keep the list short.

## End of a command

Home Assistant waits for a pause before it asks for the text. With `end_of_turn`, the app listens along and answers as soon as TinyASR judges that you have finished. It is experimental and off by default: on 433 test commands it answered about 0.1 s sooner than the default pause of 0.7 s, and cut 1.4 % of them short. The gain is larger if your satellite waits longer (**Finished speaking detection: Relaxed**, about 0.6 s).

## Privacy and recordings

Recognition happens on your Home Assistant; the only thing fetched from the internet are the models you choose. Nothing is stored by default. With `save_audio`, recordings are written to the `recordings` folder of the app configuration, reachable with the File editor or Samba share apps under `app_configs/…_tinyasr/recordings`. They contain your voice and everything heard around it. They are **not** included in backups of the app.

The text in the app log (`log_text`) is visible to every administrator of your Home Assistant.

## Performance

On a Raspberry Pi 5 with the default options, a phrase of 2–3 seconds was recognized in 0.07–0.17 seconds, and the idle app used about 85 MB of memory. This is a first observation, not a benchmark. Each additional model needs more memory, roughly 30–60 MB (measured on a PC).

## Troubleshooting

- **The integration is not discovered.** Add the **Wyoming Protocol** integration by hand. The host name and port `10300` are needed; the host name is on the app's information page.
- **Recognition fails with "unsupported language".** Add the model of the assistant's language to `models`, see [Other languages](#other-languages).
- **A language is missing.** The app log tells why a model could not be loaded; the first download needs the internet.
- **Words are often wrong.** Try `hints` for names, or `beam: 8`. Far-field microphones are the weak spot of this model; see the [benchmark](https://github.com/Joni-Lover/wyoming-tinyasr/blob/main/docs/BENCHMARK.md).

## Support

Open an [issue](https://github.com/Joni-Lover/wyoming-tinyasr/issues) and include the app log. Problems with the model itself belong to [TinyASR](https://github.com/dkaraush/tinyasr/issues).

## License

The app is licensed under GPL-3.0. It includes TinyASR (Apache-2.0) and the Silero VAD model (MIT).
