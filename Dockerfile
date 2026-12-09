# One image runs all three ETL stages (and the tests). Built as in Lab 09.
FROM python:3.13-slim

LABEL org.opencontainers.image.title="airports-etl" \
      org.opencontainers.image.description="ETL pipeline: OurAirports airports and countries to a per-country airport summary" \
      org.opencontainers.image.source="https://github.com/andrew-lohman123/airports-etl-pipeline" \
      org.opencontainers.image.version="1.0.0" \
      org.opencontainers.image.licenses="MIT"

# uv in a fixed version, copied out of the official uv image
COPY --from=ghcr.io/astral-sh/uv:0.12.18 /uv /bin/uv

# An ordinary user, so the pipeline does not run as root
RUN useradd --create-home app

WORKDIR /app

# Dependency files before the code: a code change then reuses the cached install below.
COPY pyproject.toml uv.lock ./
# Install exactly the packages in uv.lock into /app/.venv. The dev group (pytest) is
# kept on purpose, so that the tests can run inside the container.
RUN uv sync --frozen --no-install-project --no-cache

# Code, tests, the sample data, and the expected output of the sample run
COPY src/ ./src/
COPY tests/ ./tests/
COPY data/ ./data/
COPY expected_output/ ./expected_output/

# The results go to /app/output. Mount a host folder there so they outlive the container.
RUN mkdir -p /app/output && chown app:app /app/output

ENV PATH=/app/.venv/bin:${PATH} \
    PYTHONPATH=/app/src \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

USER app

# No CMD: without arguments the pipeline runs on the sample in /app/data.
# Arguments after the image name go to the pipeline, for example --help.
ENTRYPOINT ["python", "-m", "airports_etl.pipeline"]
