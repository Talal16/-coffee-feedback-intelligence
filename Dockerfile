FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY apps ./apps
COPY cfi ./cfi
RUN pip install --no-cache-dir "fastapi>=0.115,<1" "uvicorn[standard]>=0.30,<1" "pydantic-settings>=2.5,<3"
EXPOSE 8000
CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
