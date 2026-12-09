#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
بات مافیا برای پیام‌رسان بله
============================

اجرا:

    export BALE_TOKEN="توکنی که از @BotFather گرفتی"
    pip install -r requirements.txt
    python3 -m bot.main

ساختار:
    bot/engine/  موتور بازی (مستقل از بله، تست‌شده با خودبازی)
    bot/app/     اتصال به بله: هندلرها، دکمه‌ها، متن‌ها
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys

try:
    from bale import Bot, CallbackQuery, Message
except ModuleNotFoundError:          # پیام خوانا به‌جای Traceback
    raise SystemExit(
        "⚠️  کتابخانهٔ python-bale-bot نصب نیست.\n\n"
        "   pip install -r requirements.txt\n\n"
        "  (اگر از venv استفاده می‌کنی، اول فعالش کن.)\n"
    )

from .app import handlers as H
from .app import texts as T
from .config import Config

log = logging.getLogger("mafia")


def build_bot(token: str) -> Bot:
    bot = Bot(token=token)

    # ----------------------------- پیام‌ها -----------------------------
    @bot.listen("on_message")
    async def on_message(message: Message) -> None:
        text = (message.content or "").strip()
        if not text.startswith("/"):
            return
        cmd = text.split()[0].lstrip("/").split("@")[0].lower()

        # فقط دستورات شناخته‌شده
        routes = {
            "start": H.cmd_start,
            "help": H.cmd_help,
            "rules": H.cmd_help,
            "mafia": H.cmd_mafia,
            "join": H.cmd_join,
            "leave": H.cmd_leave,
            "me": H.cmd_me,
            "status": H.cmd_status,
            "settings": H.cmd_rules_admin,
            "vote": H.cmd_vote,
            "pass": H.cmd_pass,
            "cancel": H.cmd_cancel,
        }
        if cmd == "start" and message.chat.type != "private":
            # در گروه /start به معنای شروع بازی است
            await H.cmd_start_game(message, bot)
            return
        fn = routes.get(cmd)
        if fn:
            try:
                await fn(message, bot)
            except Exception:
                log.exception("command /%s failed", cmd)

    # ----------------------------- دکمه‌ها ------------------------------
    @bot.listen("on_callback")
    async def on_callback(cb: CallbackQuery) -> None:
        try:
            await H.on_callback(cb, bot)
        except Exception:
            log.exception("callback failed: %s", cb.data)

    # ----------------------------- خطاها --------------------------------
    @bot.listen("on_error")
    async def on_error(event: str, exc: Exception) -> None:
        log.exception("event %s failed", event)

    @bot.listen("on_ready")
    async def on_ready() -> None:
        # اولین کاری که بعد از اتصال انجام می‌شود: دور ریختن صف کهنه
        await _drain_backlog(bot)
        log.info("bot ready: %s", bot.user)

    return bot


async def _drain_backlog(bot: Bot) -> None:
    """
    پاک کردن پیام‌های کهنهٔ صف قبل از شروع.

    چرا مهم است: اگر بات در GitHub Actions (یا هر جای دیگری) هر چند ساعت
    ری‌استارت شود، صفِ آپدیت‌های قدیمی دوباره تحویل داده می‌شود و بات
    ممکن است دستورهای چند ساعت پیش را دوباره اجرا کند (مثلاً `/mafia` تکراری).
    با فراخوانی `getUpdates` بدون offset و صرف‌نظر کردن از نتیجه، صف خالی می‌شود.
    """
    try:
        stale = await bot.get_updates(limit=100)
        if stale:
            log.info("صف قدیمی پاک شد: %d آپدیت نادیده گرفته شد", len(stale))
    except Exception as e:
        log.debug("drain failed: %s", e)


def main() -> None:
    cfg = Config.from_env()
    cfg.validate()

    logging.basicConfig(
        level=cfg.log_level,
        format="%(asctime)s  %(levelname)-7s %(name)s: %(message)s",
    )
    bot = build_bot(cfg.token)

    async def runner() -> None:
        """
        اجرای بات تا وقتی سیگنال خاموشی برسد.

        GitHub Actions وقتی job را قطع می‌کند SIGTERM می‌فرستد؛ اگر آن را
        بگیریم، بات تمیز بسته می‌شود و لاگ «قطع شد» با خطای عجیب پر نمی‌شود.
        """
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                loop.add_signal_handler(sig, stop.set)
            except (NotImplementedError, RuntimeError):
                pass          # ویندوز: پشتیبانی نمی‌شود

        task = asyncio.create_task(bot.connect())
        done, _ = await asyncio.wait({task, asyncio.ensure_future(stop.wait())},
                                     return_when=asyncio.FIRST_COMPLETED)
        if task in done:
            task.result()      # اگر خودش خطا داد، بالا بیاید
        else:
            log.info("سیگنال خاموشی رسید — بستن تمیز بات…")
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
        await bot.close()
        log.info("بات بسته شد.")

    log.info("starting bot…")
    try:
        asyncio.run(runner())
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        # توکن غلط، مسدود بودن شبکه، یا هر خطای کشندهٔ دیگر.
        # با کد خطا خارج می‌شویم تا حلقهٔ ری‌استارت بی‌فایده نچرخد.
        log.error("بات به‌درستی اجرا نشد: %s: %s", type(exc).__name__, exc)
        if "token" in str(exc).lower() or "unauthorized" in str(exc).lower():
            log.error("→ توکن را بررسی کن: باید مثل 123456789:AAH... باشد و از BotFather بله آمده باشد.")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
