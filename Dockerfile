FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --include=dev --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      ocrmypdf tesseract-ocr-eng tesseract-ocr-fra tesseract-ocr-ben tesseract-ocr-hin tesseract-ocr-osd \
      pngquant libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/doco ./doco
COPY --from=web /web/dist ./web
ENV PATH=/opt/venv/bin:$PATH DOCO_DATA=/data DOCO_WEB=/app/web PYTHONDONTWRITEBYTECODE=1 \
    DOCO_REQUIRE_MARKER=1 \
    OMP_THREAD_LIMIT=1
USER 1000:1000
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
CMD ["uvicorn", "doco.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
