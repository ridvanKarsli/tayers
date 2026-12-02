# TAYERS analiz motoru: tek seferlik komutlar (analysis) ve sürekli çalışan zamanlayıcı (scheduler)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# osmium-tool: Türkiye OSM dosyasından il kesiti üretir (C++, düşük bellek; DECISIONS D-033).
RUN apt-get update \
 && apt-get install -y --no-install-recommends osmium-tool \
 && rm -rf /var/lib/apt/lists/*

# Root olmayan kullanıcı
RUN useradd --create-home --uid 10001 tayers
WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install .

USER tayers
WORKDIR /workspace
ENTRYPOINT ["tayers"]
CMD ["--help"]
