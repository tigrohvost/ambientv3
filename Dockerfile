FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends csound ffmpeg ca-certificates && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --uid 10001 ambientgen
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY schemas ./schemas
COPY presets ./presets
RUN pip install --no-cache-dir .
USER ambientgen
ENTRYPOINT ["ambientgen"]

