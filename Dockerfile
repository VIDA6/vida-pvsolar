FROM python:3.12-slim

ARG VIDA_GIT_SHA=""
ARG VIDA_GIT_BRANCH=""
ARG VIDA_BUILD_ID=""
ARG VIDA_BUILD_TIMESTAMP=""

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    VIDA_GIT_SHA=${VIDA_GIT_SHA} \
    VIDA_GIT_BRANCH=${VIDA_GIT_BRANCH} \
    VIDA_BUILD_ID=${VIDA_BUILD_ID} \
    VIDA_BUILD_TIMESTAMP=${VIDA_BUILD_TIMESTAMP}

LABEL org.opencontainers.image.title="Vida PVSolar Engineering Platform" \
      org.opencontainers.image.version="1.1.0-rc2" \
      org.opencontainers.image.revision="${VIDA_GIT_SHA}"

WORKDIR /app

RUN useradd --create-home --uid 10001 vida
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-eng tesseract-ocr-fas poppler-utils \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY frontend ./frontend
COPY README.md ./README.md
COPY integrations/solarsanj/website ./integrations/solarsanj/website

# Fail build if VIDA AI SPA assets were not packaged.
RUN test -f /app/frontend/vida-ui/index.html
RUN test -f /app/integrations/solarsanj/website/calculator4.html \
    && test -f /app/integrations/solarsanj/website/data/panels.json \
    && test -f /app/integrations/solarsanj/website/data/inverters.json \
    && test -f /app/integrations/solarsanj/website/data/batteries.json

# The process runs as vida and must be able to create the panel session database.
RUN mkdir -p /app/data && chown vida:vida /app/data

USER vida
EXPOSE 8080

CMD ["python", "-m", "app.run"]

