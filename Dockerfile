FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.17 /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core libgomp1 && apt-get clean
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-cache && mkdir /data && chown 10001:10001 /data
COPY main.py ./
COPY core core
COPY cogs cogs
COPY database database
COPY services services
ENV BOT_DATA_DIR=/data
USER 10001:10001
CMD ["/app/.venv/bin/python", "-u", "main.py"]
