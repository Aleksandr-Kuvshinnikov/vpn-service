FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN useradd --create-home --uid 1000 app
WORKDIR /app

COPY requirements.prod.txt .
RUN pip install -r requirements.prod.txt

COPY tg_bot ./tg_bot
COPY assets ./assets

USER app

CMD ["python", "-m", "tg_bot.main"]
