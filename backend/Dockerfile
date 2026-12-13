FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1
WORKDIR /app/backend
RUN pip install --no-cache-dir uv==0.13.15
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./
RUN useradd --create-home --uid 10001 lifeguard && mkdir /data && chown lifeguard:lifeguard /data
USER lifeguard
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD ["/app/backend/.venv/bin/python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health')"]
CMD ["/app/backend/.venv/bin/uvicorn", "app.launcher:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
