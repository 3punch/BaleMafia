# ---------------------------------------------------------------------------
# ایمیج سبک برای اجرای بات مافیا روی هر میزبان ابری
# ساخت:  docker build -t bale-mafia .
# اجرا:  docker run -e BALE_TOKEN="123:ABC" bale-mafia
# ---------------------------------------------------------------------------
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# اول وابستگی‌ها (کش بهتر)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# بعد کد
COPY bot/ ./bot/
COPY README-bot.md ./

# کاربر غیرروت (امنیت)
RUN useradd -m -u 1000 mafia && chown -R mafia:mafia /app
USER mafia

# توکن فقط از متغیر محیطی خوانده می‌شود؛ هرگز در ایمیج نیست
ENV LOG_LEVEL=INFO

STOPSIGNAL SIGTERM

CMD ["python3", "-m", "bot.main"]
