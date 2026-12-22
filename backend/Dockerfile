FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install backend dependencies
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

# Copy backend application, migrations, scripts, and workspace seed/source files
# Preserves ROOT_DIR = Path(__file__).resolve().parents[3] -> /app
COPY backend/app /app/backend/app
COPY backend/migrations /app/backend/migrations
COPY backend/scripts /app/backend/scripts
COPY backend/alembic.ini /app/backend/alembic.ini
COPY backend/pyproject.toml /app/backend/pyproject.toml
COPY backend/docker-entrypoint.sh /app/backend/docker-entrypoint.sh
COPY seed_data.json /app/seed_data.json
COPY source_manifest.json /app/source_manifest.json
COPY ai_cases.json /app/ai_cases.json
COPY sources /app/sources

RUN sed -i 's/\r$//' /app/backend/docker-entrypoint.sh && \
    chmod +x /app/backend/docker-entrypoint.sh && \
    mkdir -p /app/uploads

EXPOSE 8000

ENTRYPOINT ["/app/backend/docker-entrypoint.sh"]
