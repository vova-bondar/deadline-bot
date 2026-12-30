FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install .

RUN useradd --create-home bot && mkdir /data && chown bot /data
USER bot

ENV DATABASE_URL=sqlite:////data/deadlines.db
VOLUME /data

CMD ["python", "-m", "deadline_bot"]
