FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app/gateway

COPY gateway/pyproject.toml gateway/uv.lock ./
COPY shared /app/shared
RUN pip install --no-cache-dir uv \
    && uv sync --frozen --no-dev --no-install-project

COPY gateway/*.py ./

EXPOSE 4002

CMD ["uv", "run", "--no-sync", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "4002"]
