# ===== Stadio 1: compila il frontend (React + Vite + Tailwind + shadcn/ui) =====
FROM node:22-alpine AS frontend-build
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ===== Stadio 2: immagine finale (Python 3.12.10) =====
# Se il tag non esistesse piu' su Docker Hub, usa python:3.12-slim
FROM python:3.12.10-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_MODE=admin

# utente non-root
RUN useradd --create-home --uid 1000 appuser
WORKDIR /app

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./
COPY --from=frontend-build /frontend/dist ./static

# cartelle per database (volume con nome) e backup (cartella montata)
RUN mkdir -p /app/data /app/backups && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# migra (con backup automatico) e poi avvia un solo processo Uvicorn
CMD ["sh", "-c", "python -m app.cli migrate && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
