# -*- coding: utf-8 -*-
"""
handlers.py — اتصال موتور بازی به بله
======================================

طراحی:
  * هر گروه (chat_id) حداکثر یک بازی فعال دارد.
  * همهٔ اقدام‌های حساس (کارت نقش، اقدام شب) **در چت خصوصی** انجام می‌شود؛
    در گروه فقط رخدادهای عمومی اعلام می‌شوند.
  * وضعیت در حافظه نگه داشته می‌شود (کافی برای یک بات گروهی)؛ برای اجرای
    چندسروره، `STATE` را به Redis منتقل کنید.
"""

from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import replace
from typing import Optional

from bale import Bot, CallbackQuery, Message
from bale.request import Route

from ..engine.game import Game, GameError, Phase
from ..engine.roles import ROLES, SCENARIOS, Rules, Side
from . import keyboards as KB
from . import texts as T
from . import transport as TX

log = logging.getLogger(__name__)


def uid_of(obj) -> int:
    """
    شناسهٔ عددی کاربر/چت از یک آبجکت بله.

    نکته: در python-bale-bot، `User.user_id` رشته برمی‌گرداند
    (`str(self.id)`) در حالی که `Chat.id` عدد است. اگر این‌ها را قاطی کنیم،
    یک نفر می‌تواند دو صندلی بگیرد (کلید `'5'` و `5` در دیکشنری جدا هستند).
    """
    return int(obj.user_id if hasattr(obj, "user_id") else obj.id)

# chat_id -> Game
GAMES: dict[int, Game] = {}
# user_id -> chat_id  (برای اینکه بدانیم کارت را کجا بفرستیم)
PLAYER_CHAT: dict[int, int] = {}
# شمارندهٔ تایمر برای توقف
TIMERS: dict[int, asyncio.Task] = {}


# ---------------------------------------------------------------------------
# ابزارها
# ---------------------------------------------------------------------------
async def ack(bot: Bot, cb: CallbackQuery) -> None:
    """
    بستن چرخ‌فلکِ دکمه.

    توجه: `python-bale-bot` نسخهٔ ۲.۵.۰ متد `answerCallbackQuery` ندارد،
    پس مستقیم با کلاینت HTTP خودش صدا می‌زنیم. اگر API پاسخ نداد،
    بازی نباید متوقف شود — فقط لاگ می‌کنیم.
    """
    if not getattr(cb, "id", None) or not getattr(bot, "_http", None):
        return
    try:
        route = Route("POST", "answerCallbackQuery", bot.token)
        await bot._http.request(route, json={"callback_query_id": cb.id})
    except Exception as e:
        log.debug("answerCallbackQuery failed: %s", e)


def game_of(chat_id: int) -> Optional[Game]:
    return GAMES.get(chat_id)


async def is_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    try:
        admins = await bot.get_chat_administrators(chat_id) or []
        return any(int(a.user.user_id) == int(user_id) for a in admins)
    except Exception:
        return True      # در نبود دسترسی، مانع بازی نشو


# کاربرانی که ثابت شده می‌توانیم به‌شان پیام خصوصی بفرستیم
REACHABLE: set[int] = set()
# کاربرانی که ثابت شده نمی‌شود (بات را استارت نکرده/بلاک کرده)
UNREACHABLE: set[int] = set()


async def dm(bot: Bot, user_id: int, text: str, components=None) -> bool:
    """
    ارسال پیام خصوصی.

    خروجی: True اگر پیام رفت، False اگر کاربر بات را استارت نکرده باشد.
    این تمایز مهم است: بدون آن، بازیکن با خیال راحت ثبت‌نام می‌کند و
    وسط بازی می‌فهمد کارت نقشش هرگز نرسیده.
    """
    user_id = int(user_id)
    try:
        await TX.send(bot, user_id, text, components=components)
        REACHABLE.add(user_id)
        UNREACHABLE.discard(user_id)
        return True
    except Exception as e:
        log.warning("DM to %s failed: %s", user_id, e)
        UNREACHABLE.add(user_id)
        REACHABLE.discard(user_id)
        return False


def is_reachable(user_id: int) -> bool:
    """وضعیت «می‌توان به این کاربر پیام داد» — سه‌حالته: بله / نه / نامعلوم."""
    user_id = int(user_id)
    if user_id in UNREACHABLE:
        return False
    return True      # نامعلوم را «بله» می‌گیریم تا بازی بیهوده بلوکه نشود


# ---------------------------------------------------------------------------
# منو و شروع
# ---------------------------------------------------------------------------
async def cmd_start(message: Message, bot: Bot) -> None:
    await TX.send(bot, message.chat.id, T.WELCOME)


async def cmd_help(message: Message, bot: Bot) -> None:
    await TX.send(bot, message.chat.id, T.HELP)


async def cmd_mafia(message: Message, bot: Bot) -> None:
    """ساخت بازی جدید یا نمایش وضعیت."""
    chat_id = int(message.chat.id)
    if chat_id in GAMES and GAMES[chat_id].phase != Phase.FINISHED:
        await TX.send(bot, message.chat.id, "⚠️ در این گروه یک بازی فعال هست. اول آن را تمام کنید.")
        return
    g = Game(chat_id=chat_id, scenario=SCENARIOS["godfather"], rules=Rules(),
             host_id=uid_of(message.from_user))
    GAMES[chat_id] = g
    await TX.send(bot, message.chat.id, T.lobby_text(g), components=KB.lobby(g))


async def cmd_join(message: Message, bot: Bot) -> None:
    g = game_of(message.chat.id)
    if not g:
        await TX.send(bot, message.chat.id, "بازی فعال نیست. با `/mafia` یکی بساز.")
        return
    if g.phase != Phase.LOBBY:
        await TX.send(bot, message.chat.id, "ثبت‌نام بسته شده است.")
        return
    try:
        g.join(uid_of(message.from_user), message.from_user.first_name or "بازیکن")
    except GameError as e:
        await TX.send(bot, message.chat.id, f"⚠️ {e}")
        return
    uid = uid_of(message.from_user)
    PLAYER_CHAT[uid] = int(message.chat.id)

    # تست دسترسی به چت خصوصی — همین‌جا، نه وسط بازی
    ok = await dm(
        bot, uid,
        f"✅ ثبت‌نام شدی: **{message.from_user.first_name}**\n"
        f"صندلی {g.players[uid].seat} از {g.max_players}\n\n"
        "کارت نقش را همین‌جا می‌فرستم. تا شروع بازی منتظر بمان.",
    )

    await TX.send(bot, message.chat.id, T.lobby_text(g), components=KB.lobby(g))
    if not ok:
        await TX.send(
            bot, message.chat.id,
            f"⚠️ **{message.from_user.first_name}** ثبت‌نام شد، اما نتوانستم به "
            "چت خصوصی‌اش پیام بدهم.\n"
            "بازیکن باید یک‌بار بات را در چت خصوصی `/start` کند، "
            "وگرنه کارت نقشش را نمی‌بیند.",
        )


async def cmd_leave(message: Message, bot: Bot) -> None:
    g = game_of(message.chat.id)
    if not g or g.phase != Phase.LOBBY:
        await TX.send(bot, message.chat.id, "الان نمی‌توانی خارج شوی.")
        return
    if g.leave(uid_of(message.from_user)):
        PLAYER_CHAT.pop(uid_of(message.from_user), None)
        await TX.send(bot, message.chat.id, T.lobby_text(g), components=KB.lobby(g))
    else:
        await TX.send(bot, message.chat.id, "شما در این بازی نبودید.")


async def cmd_start_game(message: Message, bot: Bot) -> None:
    g = game_of(message.chat.id)
    if not g:
        await TX.send(bot, message.chat.id, "بازی فعال نیست.")
        return
    if g.phase != Phase.LOBBY:
        await TX.send(bot, message.chat.id, "بازی قبلاً شروع شده.")
        return
    if uid_of(message.from_user) != g.host_id and \
            not await is_admin(bot, message.chat.id, uid_of(message.from_user)):
        await TX.send(bot, message.chat.id, "فقط سازنده یا ادمین گروه می‌تواند بازی را شروع کند.")
        return
    await start_game(bot, g, message.chat.id)


async def start_game(bot: Bot, g: Game, chat_id: int) -> None:
    # پیش از شروع مطمئن شو همه کارتشان را می‌گیرند
    blocked = [p for p in g.players.values() if not is_reachable(p.user_id)]
    if blocked:
        names = "، ".join(p.name for p in blocked)
        await TX.send(
            bot, chat_id,
            f"🛑 **بازی شروع نشد.**\n\n"
            f"این بازیکنان در چت خصوصی بات را استارت نکرده‌اند: **{names}**\n\n"
            "هر کدام باید بات را باز کنند و `/start` بزنند، بعد دوباره «شروع» را بزنید.",
        )
        return

    try:
        g.start()
    except GameError as e:
        await TX.send(bot, chat_id, f"⚠️ {e}")
        return

    await TX.send(bot,
        chat_id,
        "🎬 **بازی شروع شد.**\n\n"
        "کارت نقش هر بازیکن به‌صورت خصوصی فرستاده شد.\n"
        "اگر پیام خصوصی نگرفتی، اول بات را `/start` کن.\n\n"
        "🔮 **شب معارفه:** نوستراداموس باید انتخاب کند.",
    )
    # کارت نقش خصوصی + (برای مافیا) فهرست هم‌تیمی‌ها
    for p in g.players.values():
        sent = await dm(bot, p.user_id, T.card_text(p, g))
        if not sent:
            await TX.send(
                bot, chat_id,
                f"⚠️ کارت نقش **{p.name}** نرسید — باید بات را در چت خصوصی استارت کند.")

    # گروه شبانهٔ مافیا: یک گفت‌وگوی خصوصی مشترک نداریم، پس هر مافیا
    # فهرست هم‌تیمی‌ها را در کارت خودش دارد و رأی شب را پدرخوانده می‌دهد.
    if g.rules.mafia_private_chat:
        mafia = g.mafia_team()
        for p in mafia:
            mates = "، ".join(f"{m.name} (#{m.seat} · {m.role.name})"
                              for m in mafia if m.user_id != p.user_id) or "—"
            await dm(bot, p.user_id,
                     f"🔪 **گروه مافیا**\n\nهم‌تیمی‌های تو: {mates}\n\n"
                     "شلیک شب با **پدرخوانده** است. با هم هماهنگ کنید.",
                     components=None)

    await run_intro(bot, g, chat_id)


# ---------------------------------------------------------------------------
# شب معارفه
# ---------------------------------------------------------------------------
async def run_intro(bot: Bot, g: Game, chat_id: int) -> None:
    nost = next((p for p in g.players.values()
                 if p.role_key == "nostradamus"), None)
    if nost:
        await dm(bot, nost.user_id,
                 "🔮 **شب معارفه**\n\n"
                 "سه بازیکن را انتخاب کن تا گرداننده تعداد مافیاهای میان آن‌ها را "
                 "به تو بگوید و بعد پیش‌بینی کنی کدام ساید برنده می‌شود.",
                 components=KB.targets("nost:pick", g, exclude={nost.user_id}))
        return
    await begin_night_or_day(bot, g, chat_id)


async def begin_night_or_day(bot: Bot, g: Game, chat_id: int) -> None:
    if g.rules.start_night:
        g._enter_night()
        await night_phase(bot, g, chat_id)
    else:
        g.day = 1
        g._enter_day()
        await day_speech(bot, g, chat_id)


# ---------------------------------------------------------------------------
# شب
# ---------------------------------------------------------------------------
async def night_phase(bot: Bot, g: Game, chat_id: int) -> None:
    await TX.send(bot,
        chat_id,
        f"🌙 **شب {g.day}**\n\nشهر به خواب رفت. نقش‌ها در پیام خصوصی بیدار می‌شوند.",
    )
    # گروه مافیای شبانه — ساده: پیام خصوصی به پدرخوانده
    await prompt_next_actor(bot, g, chat_id)


async def prompt_next_actor(bot: Bot, g: Game, chat_id: int) -> None:
    if g.phase != Phase.NIGHT:
        return
    actor = g.next_night_actor()
    if actor is None:
        await resolve_night_and_continue(bot, g, chat_id)
        return

    r = actor.role_key
    exclude = set()
    only_mafia = False
    include_self = None

    if r == "watson":
        include_self = actor.user_id
    if r in ("kane", "constantine"):
        exclude = {actor.user_id}

    if not g.has_night_ability(actor):
        # توان مصرف شده: بی‌صدا رد شو
        g.night_actions[actor.user_id] = {"type": "pass"}
        await prompt_next_actor(bot, g, chat_id)
        return

    if r == "godfather":
        comps = KB.godfather_choice(g)
    elif r == "constantine":
        dead = [p for p in g.players.values()
                if not p.alive and not p.revealed_side
                and p.death_cause not in ("sixth", "kane")]
        comps = KB.kb(
            [(KB.Btn(f"🕯 {p.name}", callback_data=f"con:{p.user_id}")) for p in dead]
            + [KB.Btn("⏭ رد کردن", callback_data="con:pass")]
        ) if dead else KB.night_none()
    else:
        comps = KB.targets(f"night:{r}", g, exclude=exclude,
                           include_self_id=include_self)

    await dm(bot, actor.user_id, T.night_prompt(actor, g), components=comps)

    # سایرین منتظرند؛ یک تایمر ایمنی تا بازی معطل نماند
    schedule_night_timeout(bot, g, chat_id)


def schedule_night_timeout(bot: Bot, g: Game, chat_id: int) -> None:
    key = chat_id
    old = TIMERS.get(key)
    if old and not old.done():
        old.cancel()

    async def waiter():
        await asyncio.sleep(90)
        if g.phase == Phase.NIGHT:
            await TX.send(bot, chat_id,
                                   "⏳ زمان شب تمام شد. اقدام‌های انجام‌نشده نادیده گرفته می‌شوند.")
            await resolve_night_and_continue(bot, g, chat_id)

    TIMERS[key] = asyncio.create_task(waiter())


async def resolve_night_and_continue(bot: Bot, g: Game, chat_id: int) -> None:
    if g.phase != Phase.NIGHT:
        return
    report = g.resolve_night()
    await TX.send(bot, chat_id, T.dawn_text(report, g))
    if g.check_winner():
        await finish(bot, g, chat_id)
        return
    g.start_day_after_dawn()
    await day_speech(bot, g, chat_id)


# ---------------------------------------------------------------------------
# روز — صحبت نوبتی
# ---------------------------------------------------------------------------
async def day_speech(bot: Bot, g: Game, chat_id: int) -> None:
    speaker = g.current_speaker()
    if speaker is None:
        await start_nominations(bot, g, chat_id)
        return
    await TX.send(bot,
        chat_id,
        f"🗣 **نوبت صحبت: {speaker.name}** (صندلی {speaker.seat})\n"
        f"⏱ {g.rules.speech_seconds} ثانیه\n\n"
        "_بقیه ساکت باشند. صاحب نوبت می‌تواند چالش بدهد._",
        components=KB.speak() if g.rules.allow_challenge else None,
    )
    schedule_speech_timeout(bot, g, chat_id, speaker.user_id)


def schedule_speech_timeout(bot: Bot, g: Game, chat_id: int,
                            speaker_id: int) -> None:
    key = chat_id
    old = TIMERS.get(key)
    if old and not old.done():
        old.cancel()

    async def waiter():
        await asyncio.sleep(max(10, g.rules.speech_seconds))
        if g.phase == Phase.SPEECH and g.current_speaker() and \
                g.current_speaker().user_id == speaker_id:
            await TX.send(bot, chat_id, "⏱ زمان تمام شد. نفر بعد.")
            await next_speaker(bot, g, chat_id)

    TIMERS[key] = asyncio.create_task(waiter())


async def next_speaker(bot: Bot, g: Game, chat_id: int) -> None:
    nxt = g.advance_speech()
    if nxt is None:
        await start_nominations(bot, g, chat_id)
    else:
        await day_speech(bot, g, chat_id)


async def start_nominations(bot: Bot, g: Game, chat_id: int) -> None:
    g.start_nomination()
    await TX.send(bot,
        chat_id,
        "🎯 **فاز نامزدی**\n\n"
        "هر کس می‌تواند یک نفر را نامزد کند (حداکثر ۳ نامزد).\n"
        "با دکمه‌ها انتخاب کنید، بعد «پایان نامزدی».",
        components=KB.nomination(g),
    )
    schedule_nomination_timeout(bot, g, chat_id)


def schedule_nomination_timeout(bot: Bot, g: Game, chat_id: int) -> None:
    old = TIMERS.get(chat_id)
    if old and not old.done():
        old.cancel()

    async def waiter():
        await asyncio.sleep(60)
        if g.phase == Phase.NOMINATE:
            if g.nominations:
                await open_vote(bot, g, chat_id)
            else:
                await TX.send(bot, chat_id, "⏳ کسی نامزد نشد. شب فرا می‌رسد.")
                await go_night(bot, g, chat_id)

    TIMERS[chat_id] = asyncio.create_task(waiter())


async def open_vote(bot: Bot, g: Game, chat_id: int) -> None:
    try:
        g.start_vote()
    except GameError as e:
        await TX.send(bot, chat_id, f"⚠️ {e}")
        return
    names = "، ".join(f"{g.players[n].name} (#{g.players[n].seat})"
                      for n in g.nominations)
    await TX.send(bot,
        chat_id,
        f"🗳 **رأی‌گیری**\n\nنامزدها: {names}\n\n"
        + ("" if g.rules.mafia_day_vote else "🔒 در این سناریو مافیا رأی نمی‌دهد.\n")
        + "با دکمهٔ نام بازیکن رأی بدهید.",
        components=KB.vote(g),
    )
    schedule_vote_timeout(bot, g, chat_id)


def schedule_vote_timeout(bot: Bot, g: Game, chat_id: int) -> None:
    old = TIMERS.get(chat_id)
    if old and not old.done():
        old.cancel()

    async def waiter():
        await asyncio.sleep(75)
        if g.phase == Phase.VOTE:
            await close_vote_and_continue(bot, g, chat_id)

    TIMERS[chat_id] = asyncio.create_task(waiter())


async def close_vote_and_continue(bot: Bot, g: Game, chat_id: int) -> None:
    res = g.close_vote()
    try:
        tally = g.vote_tally()
    except Exception:
        tally = {}
    if tally:
        rows = "\n".join(f"  {g.players[u].name}: {v} رأی"
                         for u, v in sorted(tally.items(), key=lambda x: -x[1]))
        await TX.send(bot, chat_id, f"📊 **شمارش آرا**\n{rows}")

    if res["result"] == "defense":
        cand = g.players[res["candidate"]]
        await TX.send(bot, 
            chat_id,
            f"🗣 **دفاعیه: {cand.name}**\n"
            f"⏱ {g.rules.defense_seconds} ثانیه فرصت دارد.",
            components=KB.defense(cand.user_id),
        )
        schedule_defense_timeout(bot, g, chat_id)
        return
    await after_lynch(bot, g, chat_id, res)


def schedule_defense_timeout(bot: Bot, g: Game, chat_id: int) -> None:
    old = TIMERS.get(chat_id)
    if old and not old.done():
        old.cancel()

    async def waiter():
        await asyncio.sleep(max(20, g.rules.defense_seconds))
        if g.phase == Phase.DEFENSE:
            await start_runoff(bot, g, chat_id)

    TIMERS[chat_id] = asyncio.create_task(waiter())


async def start_runoff(bot: Bot, g: Game, chat_id: int) -> None:
    res = g.finish_defense()
    if res["result"] != "runoff":
        await after_lynch(bot, g, chat_id, res)
        return
    cand = g.players[res["candidate"]]
    await TX.send(bot,
        chat_id,
        f"🗳 **رأی نهایی دربارهٔ {cand.name}**\n\n"
        "آیا او باید اعدام شود؟",
        components=KB.vote(g),
    )
    schedule_runoff_timeout(bot, g, chat_id)


def schedule_runoff_timeout(bot: Bot, g: Game, chat_id: int) -> None:
    old = TIMERS.get(chat_id)
    if old and not old.done():
        old.cancel()

    async def waiter():
        await asyncio.sleep(60)
        if g.phase == Phase.RUNOFF:
            res = g.close_runoff()
            await after_lynch(bot, g, chat_id, res)

    TIMERS[chat_id] = asyncio.create_task(waiter())


async def after_lynch(bot: Bot, g: Game, chat_id: int, res: dict) -> None:
    await TX.send(bot, chat_id, T.lynch_text(res, g))
    if g.check_winner():
        await finish(bot, g, chat_id)
        return
    await go_night(bot, g, chat_id)


async def go_night(bot: Bot, g: Game, chat_id: int) -> None:
    if g.day >= g.rules.max_days:
        g.declare_draw("سقف روزها پر شد")
        await finish(bot, g, chat_id)
        return
    g._enter_night()
    await night_phase(bot, g, chat_id)


async def finish(bot: Bot, g: Game, chat_id: int) -> None:
    await TX.send(bot, chat_id, T.winner_text(g))
    GAMES.pop(chat_id, None)
    old = TIMERS.pop(chat_id, None)
    if old and not old.done():
        old.cancel()
    for uid in list(PLAYER_CHAT):
        PLAYER_CHAT.pop(uid, None)


# ---------------------------------------------------------------------------
# خروجی‌های عمومی (کارت / وضعیت)
# ---------------------------------------------------------------------------
async def cmd_me(message: Message, bot: Bot) -> None:
    g = game_of(message.chat.id)
    if not g:
        await TX.send(bot, message.chat.id, "بازی فعال نیست.")
        return
    p = g.players.get(uid_of(message.from_user))
    if not p:
        await TX.send(bot, message.chat.id, "شما در این بازی نیستید.")
        return
    if message.chat.type != "private":
        await TX.send(bot, message.chat.id, "🔒 کارت نقش را در چت خصوصی فرستادم.")
    await dm(bot, uid_of(message.from_user), T.card_text(p, g))


async def cmd_status(message: Message, bot: Bot) -> None:
    g = game_of(message.chat.id)
    if not g:
        await TX.send(bot, message.chat.id, "بازی فعال نیست.")
        return
    await TX.send(bot, message.chat.id, T.status_text(g))


async def cmd_rules_admin(message: Message, bot: Bot) -> None:
    g = game_of(message.chat.id)
    if not g:
        await TX.send(bot, message.chat.id, "اول با `/mafia` یک بازی بساز.")
        return
    await TX.send(bot, message.chat.id, T.rules_block(g.rules), components=KB.rules(g.rules))




# ---------------------------------------------------------------------------
# دستورهای کمکی داخل بازی
# ---------------------------------------------------------------------------
async def cmd_vote(message: Message, bot: Bot) -> None:
    """رأی متنی: /vote 3 → رأی به صندلی ۳."""
    g = game_of(message.chat.id)
    if not g:
        await TX.send(bot, message.chat.id, "بازی فعال نیست.")
        return
    parts = (message.content or "").split()
    uid = uid_of(message.from_user)
    if len(parts) < 2 or not parts[1].isdigit():
        await TX.send(bot, message.chat.id, "شکل درست: `/vote 3` — شمارهٔ صندلی نامزد.")
        return
    seat = int(parts[1])
    target = next((p for p in g.players.values() if p.seat == seat), None)
    if not target:
        await TX.send(bot, message.chat.id, "چنین صندلی‌ای وجود ندارد.")
        return
    try:
        g.vote(uid, target.user_id)
        tally = g.vote_tally()
    except GameError as e:
        await TX.send(bot, message.chat.id, f"⚠️ {e}")
        return
    txt = "\n".join(f"  {g.players[u].name}: {v}"
                    for u, v in sorted(tally.items(), key=lambda x: -x[1]))
    await TX.send(bot, message.chat.id, f"🗳 رأی ثبت شد.\n\n{txt}")
    if len(g.votes) >= g.eligible_voters():
        if g.phase == Phase.RUNOFF:
            await after_lynch(bot, g, message.chat.id, g.close_runoff())
        else:
            await close_vote_and_continue(bot, g, message.chat.id)


async def cmd_pass(message: Message, bot: Bot) -> None:
    """پایان نوبت صحبت."""
    g = game_of(message.chat.id)
    if not g:
        return
    sp = g.current_speaker()
    if g.phase == Phase.SPEECH and sp and sp.user_id == uid_of(message.from_user):
        await next_speaker(bot, g, message.chat.id)


async def cmd_cancel(message: Message, bot: Bot) -> None:
    """لغو بازی توسط سازنده یا ادمین گروه."""
    g = game_of(message.chat.id)
    if not g:
        await TX.send(bot, message.chat.id, "بازی فعالی نیست.")
        return
    allowed = (uid_of(message.from_user) == g.host_id
               or await is_admin(bot, message.chat.id, uid_of(message.from_user)))
    if not allowed:
        await TX.send(bot, message.chat.id, "فقط سازنده یا ادمین گروه می‌تواند بازی را لغو کند.")
        return
    g.declare_draw("بازی توسط میزبان لغو شد")
    await TX.send(bot, message.chat.id, "🛑 بازی لغو شد.", components=None)
    await finish(bot, g, message.chat.id)


# ---------------------------------------------------------------------------
# دکمه‌ها
# ---------------------------------------------------------------------------
async def on_callback(cb: CallbackQuery, bot: Bot) -> None:
    await ack(bot, cb)
    data = (cb.data or "").split(":")
    if not data or not data[0]:
        return
    msg = cb.message
    chat_id = int(msg.chat.id) if msg else None
    uid = uid_of(cb.user)
    g = game_of(chat_id) if chat_id else None
    head = data[0]

    try:
        # -------------------- لابی --------------------
        if head == "join":
            if not g:
                return
            g.join(uid, cb.user.first_name or "بازیکن")
            await TX.edit(bot, chat_id, msg.message_id, T.lobby_text(g),
                                   components=KB.lobby(g))
            return

        if head == "leave":
            if g and g.leave(uid):
                await TX.edit(bot, chat_id, msg.message_id, T.lobby_text(g),
                                       components=KB.lobby(g))
            return

        if head == "start":
            if g:
                await start_game(bot, g, chat_id)
            return

        if head == "help":
            await dm(bot, uid, T.HELP)
            return

        # -------------------- منوی ادمین --------------------
        if head == "admin":
            sub = data[1] if len(data) > 1 else "back"
            if sub == "rules" and g:
                await TX.edit(bot, chat_id, msg.message_id,
                                       T.rules_block(g.rules),
                                       components=KB.rules(g.rules))
            elif sub == "scenario":
                await TX.edit(bot, chat_id, msg.message_id,
                                       "🎬 سناریو را انتخاب کن:",
                                       components=KB.scenario_menu())
            else:
                await TX.edit(bot, chat_id, msg.message_id,
                                       "⚙️ **تنظیمات**",
                                       components=KB.admin_menu())
            return

        if head == "rule" and g:
            key = data[1]
            r = g.rules
            if key == "start_night":
                r.start_night = not r.start_night
            elif key == "lynch":
                order = ["plurality", "majority", "none"]
                r.lynch_threshold = order[(order.index(r.lynch_threshold) + 1) % 3]
            elif key == "mafia_vote":
                r.mafia_day_vote = not r.mafia_day_vote
            elif key == "challenge":
                r.allow_challenge = not r.allow_challenge
            elif key == "speech":
                r.speech_seconds = 45 if r.speech_seconds == 30 else (
                    20 if r.speech_seconds == 45 else 30)
            elif key == "reveal":
                r.reveal_on_death = not r.reveal_on_death
            await TX.edit(bot, chat_id, msg.message_id, T.rules_block(r),
                                   components=KB.rules(r))
            return

        if head == "scenario":
            if g and g.phase == Phase.LOBBY:
                key = data[1]
                if key in SCENARIOS:
                    g.scenario = SCENARIOS[key]
                    await TX.edit(bot, chat_id, msg.message_id,
                                           T.lobby_text(g),
                                           components=KB.lobby(g))
            return

        if not g:
            return

        # -------------------- شب معارفه --------------------
        if head == "nost":
            nost = g.players.get(uid)
            if not nost or nost.role_key != "nostradamus":
                return
            if data[1] == "pick":
                # سه انتخاب مرحله‌ای
                pending = getattr(g, "_nost_picks", [])
                if len(data) > 2 and data[2] != "pass":
                    tid = int(data[2])
                    if tid not in pending:
                        pending.append(tid)
                g._nost_picks = pending
                if len(pending) < 3:
                    await TX.edit(bot, 
                        chat_id, msg.message_id,
                        f"🔮 انتخاب‌های تو: {len(pending)}/۳\nبعدی را انتخاب کن.",
                        components=KB.targets("nost:pick", g,
                                              exclude=set(pending) | {uid}))
                else:
                    info = g.nostradamus_pick(uid, pending)
                    await TX.edit(bot, 
                        chat_id, msg.message_id,
                        f"🔮 از میان سه نفرِ انتخابی، **{info['mafia_in_picks']}** مافیا بود.\n\n"
                        "پیش‌بینی می‌کنی کدام ساید برنده می‌شود؟",
                        components=KB.kb(
                            [KB.Btn("🌿 شهر", callback_data="nost:side:town")],
                            [KB.Btn("🔪 مافیا", callback_data="nost:side:mafia")],
                        ))
            elif data[1] == "side":
                g.nostradamus_choose_side(uid, data[2])
                await TX.edit(bot, chat_id, msg.message_id,
                                       "🔮 ثبت شد. از این پس برای برد ساید انتخابی‌ات بازی کن.")
                await begin_night_or_day(bot, g, chat_id)
            return

        # -------------------- اقدام‌های شب --------------------
        if head == "gf":                     # انتخاب نوع اقدام پدرخوانده
            if data[1] == "shoot":
                await TX.edit(bot, chat_id, msg.message_id,
                                       "🔪 هدف شلیک امشب:",
                                       components=KB.targets("gfshoot", g,
                                                             exclude={uid}))
            elif data[1] == "sixth":
                await TX.edit(bot, 
                    chat_id, msg.message_id,
                    "👁 اول یک بازیکن را انتخاب کن:",
                    components=KB.targets("sixthp", g, exclude={uid}))
            elif data[1] == "back":
                await TX.edit(bot, chat_id, msg.message_id,
                                       "🎩 اقدام امشب؟",
                                       components=KB.godfather_choice(g))
            return

        if head == "sixthp":                 # انتخاب نقش حدسی
            target = data[1]
            g._sixth_target = target
            await TX.edit(bot, 
                chat_id, msg.message_id,
                "👁 نقش او را حدس بزن:",
                components=KB.sixth_roles("sixthr"))
            return

        if head == "sixthr":
            guess = data[1]
            target = int(getattr(g, "_sixth_target", 0))
            g.godfather_sixth(uid, target, guess)
            await TX.edit(bot, chat_id, msg.message_id,
                                   "👁 حس ششم ثبت شد. امشب شلیکی انجام نمی‌شود.")
            await prompt_next_actor(bot, g, chat_id)
            return

        if head == "gfshoot":
            target = data[1]
            if target != "pass":
                g.mafia_kill(uid, int(target))
            await TX.edit(bot, chat_id, msg.message_id, "🔪 ثبت شد.")
            await prompt_next_actor(bot, g, chat_id)
            return

        if head == "night":
            role_key = data[1]
            target = data[2]
            if target == "pass":
                g.night_actions[uid] = {"type": "pass"}
            else:
                tid = int(target)
                if role_key == "watson":
                    g.watson_save(uid, tid)
                elif role_key == "leon":
                    g.leon_shoot(uid, tid)
                elif role_key == "kane":
                    g.kane_investigate(uid, tid)
                elif role_key == "sow":
                    g.sow_buy(uid, tid)
                elif role_key == "matador":
                    g.matador_block(uid, tid)
                elif role_key == "mafia":
                    g.night_actions[uid] = {"type": "pass"}
            await TX.edit(bot, chat_id, msg.message_id, "🌙 ثبت شد.")
            await prompt_next_actor(bot, g, chat_id)
            return

        if head == "con":
            target = data[1]
            if target != "pass":
                g.constantine_revive(uid, int(target))
            else:
                g.night_actions[uid] = {"type": "pass"}
            await TX.edit(bot, chat_id, msg.message_id, "🕯 ثبت شد.")
            await prompt_next_actor(bot, g, chat_id)
            return

        # -------------------- نامزدی --------------------
        if head == "nom":
            if data[1] == "done":
                if not g.nominations:
                    await dm(bot, uid, "هنوز کسی نامزد نشده است.")
                    return
                await open_vote(bot, g, chat_id)
                return
            g.nominate(uid, int(data[1]))
            names = "، ".join(f"{g.players[n].name}" for n in g.nominations)
            await TX.edit(bot, 
                chat_id, msg.message_id,
                f"🎯 **نامزدها ({len(g.nominations)}/۳):** {names}",
                components=KB.nomination(g))
            return

        # -------------------- رأی --------------------
        if head == "vote":
            if data[1] == "tally":
                tally = g.vote_tally()
                txt = "\n".join(f"  {g.players[u].name}: {v}"
                                for u, v in sorted(tally.items(), key=lambda x: -x[1]))
                await TX.send(bot, chat_id, f"📊 **آرای فعلی**\n{txt}")
                return
            phase_before = g.phase
            already = any(v.voter == uid for v in g.votes)
            g.vote(uid, int(data[1]))
            tally = g.vote_tally()
            txt = "\n".join(f"  {g.players[u].name}: {v}"
                            for u, v in sorted(tally.items(), key=lambda x: -x[1]))
            await TX.send(bot, chat_id, f"🗳 رأی ثبت شد.\n\n{txt}")
            # فقط رأی «جدید» می‌تواند رأی‌گیری را ببندد (اصلاح رأی نباید ببندد)
            if not already and len(g.votes) >= g.eligible_voters():
                if phase_before == Phase.RUNOFF:
                    await after_lynch(bot, g, chat_id, g.close_runoff())
                else:
                    await close_vote_and_continue(bot, g, chat_id)
            return

        # -------------------- دفاعیه --------------------
        if head == "def":
            if data[1] == "done" and g.phase == Phase.DEFENSE:
                await start_runoff(bot, g, chat_id)
            return

        # -------------------- صحبت --------------------
        if head == "sp":
            sp = g.current_speaker()
            if not sp or sp.user_id != uid:
                await dm(bot, uid, "الان نوبت شما نیست.")
                return
            if data[1] == "done":
                await TX.edit(bot, chat_id, msg.message_id, "✅ نوبت تمام شد.")
                await next_speaker(bot, g, chat_id)
            elif data[1] == "challenge":
                if not g.rules.allow_challenge:
                    return
                await TX.edit(bot, 
                    chat_id, msg.message_id,
                    f"🤏 **{cb.user.first_name}** چالش می‌خواهد "
                    f"({g.rules.challenge_seconds} ثانیه).",
                )
            return

    except GameError as e:
        await dm(bot, uid, f"⚠️ {e}")
    except Exception as e:
        # خطای رایج: دکمهٔ یک بازیِ تمام‌شده یا پیامِ پاک‌شده
        if "not found" in str(e).lower() or "message to edit" in str(e).lower():
            log.debug("stale callback: %s", cb.data)
            return
        log.exception("callback error: %s", e)
        await dm(bot, uid, "⚠️ خطایی رخ داد. اگر تکرار شد، بازی را با `/cancel` ببندید.")
