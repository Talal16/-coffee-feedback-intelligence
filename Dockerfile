FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml alembic.ini ./
COPY migrations ./migrations
COPY apps ./apps
COPY cfi ./cfi
COPY local_agent ./local_agent
RUN pip install --no-cache-dir .
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn apps.api.main:app --host 0.0.0.0 --port \"${PORT:-8000}\""]
