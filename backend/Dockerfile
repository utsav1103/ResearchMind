FROM ghcr.io/astral-sh/uv:0.13.13 AS uv
FROM python:3.12-slim
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
RUN useradd --system --create-home researchmind && mkdir -p /app/volumes/pdfs && chown -R researchmind:researchmind /app
USER researchmind
COPY --chown=researchmind:researchmind backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev
COPY --chown=researchmind:researchmind backend/app app
COPY --chown=researchmind:researchmind backend/alembic alembic
COPY --chown=researchmind:researchmind backend/alembic.ini .
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
