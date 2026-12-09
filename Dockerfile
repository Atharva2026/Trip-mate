# --- Stage 1: build the web app ---
FROM node:22-alpine AS web
WORKDIR /web
COPY apps/web/package*.json ./
RUN npm ci
COPY apps/web/ ./
RUN npm run build

# --- Stage 2: API (serves the built web app too) ---
FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt redis

COPY services/ services/
COPY data/curated/ data/curated/
COPY data/samples/ data/samples/
COPY app.py .
COPY --from=web /web/dist apps/web/dist

EXPOSE 8000
CMD ["sh", "-c", "uvicorn services.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
