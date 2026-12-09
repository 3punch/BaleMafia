# -*- coding: utf-8 -*-
"""
transport.py — لایهٔ نازک روی `Bot` برای ارسال/ویرایش پیام
============================================================

چرا این لایه لازم است؟

`python-bale-bot` در `send_message` مقدار `reply_markup` را با
`components.to_json()` به یک **رشتهٔ JSON** تبدیل می‌کند. مستندات رسمی هم
همین را نشان می‌دهد، پس احتمالاً بله آن را می‌پذیرد؛ اما اگر API نسخهٔ
«شیء تودرتو» بخواهد، دکمه‌ها بی‌صدا غیب می‌شوند و بازی از کار می‌افتد
(چون همهٔ تعامل‌ها با دکمه است).

برای همین همهٔ ارسال‌ها از این‌جا رد می‌شوند:
  ۱) اول مسیر رسمی کتابخانه را امتحان می‌کنیم.
  ۲) اگر خطای «reply_markup نامعتبر» برگشت، یک‌بار با payload شیئی
     دوباره می‌فرستیم و حالتِ درست را برای بقیهٔ عمر پروسه cache می‌کنیم.

اجرا در حالت واقعی: اولین پیام لابی با دکمه، خودش را تصحیح می‌کند.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from bale import Bot
from bale.request import Route

log = logging.getLogger(__name__)

# None = هنوز نمی‌دانیم | True = رشتهٔ JSON کار می‌کند | False = شیء لازم است
_COMPONENTS_AS_STRING: Optional[bool] = None


def _looks_like_markup_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return ("reply_markup" in msg or "reply markup" in msg
            or "keyboard" in msg or "button" in msg or "parse" in msg)


async def _raw(bot: Bot, method: str, payload: dict) -> Any:
    """فراخوانی مستقیم API بله با payload دلخواه."""
    route = Route("POST", method, bot.token)
    return await bot._http.request(route, json=payload)


async def send(bot: Bot, chat_id, text: str, *,
               components=None, reply_to_message_id=None):
    """ارسال پیام؛ با تصحیح خودکار قالب دکمه‌ها."""
    global _COMPONENTS_AS_STRING

    # --- مسیر امن: بدون دکمه، همان تابع کتابخانه ---
    if components is None:
        return await bot.send_message(chat_id, text,
                                      reply_to_message_id=reply_to_message_id)

    if _COMPONENTS_AS_STRING is False:
        return await _raw(bot, "sendMessage", {
            "chat_id": str(chat_id),
            "text": text,
            **({"reply_to_message_id": reply_to_message_id}
               if reply_to_message_id else {}),
            "reply_markup": components.to_dict(),
        })

    try:
        res = await bot.send_message(chat_id, text, components=components,
                                     reply_to_message_id=reply_to_message_id)
        _COMPONENTS_AS_STRING = True
        return res
    except Exception as exc:
        if not _looks_like_markup_error(exc):
            raise
        log.warning("قالب دکمه پذیرفته نشد؛ سوئیچ به حالت شیء. (%s)", exc)
        _COMPONENTS_AS_STRING = False
        return await _raw(bot, "sendMessage", {
            "chat_id": str(chat_id),
            "text": text,
            **({"reply_to_message_id": reply_to_message_id}
               if reply_to_message_id else {}),
            "reply_markup": components.to_dict(),
        })


async def edit(bot: Bot, chat_id, message_id, text: str, *, components=None):
    """ویرایش پیام (مثلاً لابی زنده یا منوی قواعد)."""
    global _COMPONENTS_AS_STRING

    if components is None:
        return await bot.edit_message(chat_id, message_id, text)

    if _COMPONENTS_AS_STRING is False:
        return await _raw(bot, "editMessageText", {
            "chat_id": str(chat_id),
            "message_id": message_id,
            "text": text,
            "reply_markup": components.to_dict(),
        })

    try:
        res = await bot.edit_message(chat_id, message_id, text,
                                     components=components)
        _COMPONENTS_AS_STRING = True
        return res
    except Exception as exc:
        # «message is not modified» خطای واقعی نیست
        if "not modified" in str(exc).lower():
            return None
        if not _looks_like_markup_error(exc):
            raise
        log.warning("ویرایش با دکمهٔ رشته‌ای شکست خورد؛ سوئیچ به حالت شیء. (%s)", exc)
        _COMPONENTS_AS_STRING = False
        return await _raw(bot, "editMessageText", {
            "chat_id": str(chat_id),
            "message_id": message_id,
            "text": text,
            "reply_markup": components.to_dict(),
        })
