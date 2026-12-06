FROM python:3.11.14-slim-bookworm@sha256:65a93d69fa75478d554f4ad27c85c1e69fa184956261b4301ebaf6dbb0a3543d AS build
WORKDIR /build
RUN pip install --no-cache-dir poetry==2.2.1
COPY pyproject.toml poetry.lock ./
COPY video_summary_service ./video_summary_service
RUN poetry config virtualenvs.in-project true && poetry install --only main --no-interaction
FROM python:3.11.14-slim-bookworm@sha256:65a93d69fa75478d554f4ad27c85c1e69fa184956261b4301ebaf6dbb0a3543d
WORKDIR /build
COPY --from=build /build /build
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH=/build/.venv/bin:$PATH
USER 10001:10001
EXPOSE 8080
CMD ["python", "-m", "video_summary_service.api"]
