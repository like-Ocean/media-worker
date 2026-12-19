FROM python:3.12-slim AS base

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
	PYTHONUNBUFFERED=1 \
	PIP_NO_CACHE_DIR=1 \
	PIP_DISABLE_PIP_VERSION_CHECK=1

COPY requirements-common.txt ./

FROM base AS media-worker
COPY requirements.txt ./
RUN pip install -r requirements.txt
RUN apt-get update && apt-get install -y --no-install-recommends \
    antiword tesseract-ocr-rus tesseract-ocr-eng tesseract-ocr libreoffice-impress fonts-dejavu-core fonts-liberation util-linux passwd && \
    rm -rf /var/lib/apt/lists/* && \
    useradd --uid 10001 --no-create-home converter && \
    mkdir -p /root/uploads /root/processed /work && chmod 700 /root && \
    chmod 711 /work && ln -s /root/uploads /app/uploads && ln -s /root/processed /app/processed
COPY core ./core
COPY models ./models
COPY contracts ./contracts
COPY helpers ./helpers
COPY worker ./worker
COPY tests ./tests
CMD ["python", "-m", "worker"]
