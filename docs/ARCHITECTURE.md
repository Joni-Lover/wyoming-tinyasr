# Architecture

```
voice satellite
  -> Assist pipeline (wake word, VAD, gain)
     -> speech-to-text  -- Wyoming, TCP 10300 -->  TinyASR app (libtinyasr, en-ru-uk model)
     -> conversation agent and text-to-speech
```

The app replaces only the speech-to-text step.

## Parts

| Part | Choice | Why |
|---|---|---|
| Server | [`tinyasr/server.py`](../tinyasr/server.py): the `wyoming` package and `ctypes` | one small file, the C API is enough |
| Library | built from a pinned commit of `dkaraush/tinyasr` | upstream changes its API often; git verifies every file against the commit |
| Models | `en-ru-uk` and Silero VAD from the same commit | |
| Image | `python:3.13-slim-bookworm`, pinned by digest | one process, so no init system or shell helpers; the accuracy depends on the system libraries, so changing the base needs a benchmark run |
| Mode | whole request | Home Assistant already decides where the phrase ends |

## Behavior

- Quiet audio is made louder and silence is added around it before recognition ([measured](BENCHMARK.md#preparing-the-audio)). Saved recordings stay as received.
- One recognition runs at a time.
- A failure is reported to Home Assistant as a Wyoming `error` event.
- The app announces itself through the Supervisor `discovery` endpoint, over the Unix socket the Supervisor mounts into the container. It asks for no API token (`supervisor_api_tcp: false`). Supervisors without the socket are still served with a token.
- No port is published. The image has a `HEALTHCHECK` that asks the server to describe itself; with the watchdog switched on, the Supervisor restarts an unhealthy app.
- The only mapped folder is the app's own configuration (`/config`), for recordings.

## Ideas, not implemented

- Context hints from the names of entities and areas (`tinyasr_file_set_context`). Tried on 60 synthesised Russian commands with 20 device and room names: 4 more names were recognized, but case endings broke («у Ксюша» for «у Ксюши»), the library keeps at most 32 phrases, and 12 of 200 `golos` texts changed without a clear gain. Not worth it in this form.
- End-of-turn detection by TinyASR instead of Home Assistant.
