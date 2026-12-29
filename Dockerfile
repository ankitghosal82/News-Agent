# ==============================================================================
# DispatchOS Multi-Stage Production Dockerfile
# Stage 1: Build React/Vite frontend bundle
# Stage 2: Serve FastAPI API + static SPA bundle on port 8000
# ==============================================================================

FROM node:22-alpine AS frontend-builder
WORKDIR /build/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend \
    DATABASE_PATH=/app/backend/data/newsroom.db \
    AUDIO_CACHE_DIR=/app/backend/data/audio

WORKDIR /app
RUN pip install --no-cache-dir --upgrade pip
COPY pyproject.toml ./
COPY backend/ ./backend/
RUN pip install --no-cache-dir .

COPY --from=frontend-builder /build/frontend/dist ./frontend/dist
RUN mkdir -p /app/backend/data/audio

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
