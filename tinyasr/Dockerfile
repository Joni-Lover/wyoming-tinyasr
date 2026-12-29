# syntax=docker/dockerfile:1
FROM rust:1.100.1-slim-bookworm@sha256:47145dcd375f5f2a29b245a79009b5a341c6001cf42e9bff5f5e5ab9f4abf16a AS build
# upstream TinyASR; git checks the content of every file against this commit
ARG TINYASR_COMMIT=c2e03f26442ab2e4b9e14c3919a85eede2f86d84
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git
WORKDIR /tinyasr
# the repository holds models for many languages: fetch only what is built and shipped
RUN git init -q \
    && git remote add origin https://github.com/dkaraush/tinyasr \
    && git sparse-checkout set --no-cone /src/ /Cargo.toml /LICENSE /models/en-ru-uk.tzf.gz /models/silero_vad.onnx.gz \
    && git fetch -q --depth 1 --filter=blob:none origin "$TINYASR_COMMIT" \
    && git checkout -q FETCH_HEAD \
    && gunzip models/*.gz \
    && cargo rustc --release --lib --features c-api --crate-type cdylib

FROM python:3.13-slim-bookworm@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7
ARG BUILD_ARCH
ARG BUILD_VERSION
LABEL \
    io.hass.type="app" \
    io.hass.arch="${BUILD_ARCH}" \
    io.hass.version="${BUILD_VERSION}" \
    org.opencontainers.image.title="Home Assistant App: TinyASR" \
    org.opencontainers.image.description="Speech-to-text with TinyASR over the Wyoming protocol" \
    org.opencontainers.image.source="https://github.com/Joni-Lover/wyoming-tinyasr" \
    org.opencontainers.image.licenses="GPL-3.0-or-later"
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=build /tinyasr/target/release/libtinyasr.so /tinyasr/models/en-ru-uk.tzf /tinyasr/models/silero_vad.onnx ./
COPY --from=build /tinyasr/LICENSE ./LICENSE.tinyasr
# the licenses of what the image ships: TinyASR (above) and the Silero VAD model
ADD https://raw.githubusercontent.com/snakers4/silero-vad/446da2ad95fc90d67a3b12e12ea3f5410b9b3ec4/LICENSE ./LICENSE.silero-vad
COPY server.py catalog.py ./
# Supervisor restarts an unhealthy app when its watchdog is switched on; the long start period
# leaves time to download models on a slow connection
HEALTHCHECK --start-period=15m --start-interval=2s --interval=30s --timeout=10s \
    CMD ["python3", "-c", "import socket; s = socket.create_connection(('127.0.0.1', 10300), 5); s.sendall(b'{\"type\": \"describe\"}\\n'); assert b'info' in s.recv(64)"]
CMD ["python3", "/app/server.py"]
