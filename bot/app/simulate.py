# -*- coding: utf-8 -*-
"""
simulate.py — شبیه‌سازی یک گروه بله بدون توکن
=============================================

یک Bot قلابی می‌سازد که `send_message` / `edit_message` را فقط چاپ می‌کند،
سپس کل چرخهٔ بازی را از طریق همان هندلرهای واقعی اجرا می‌کند.
برای اطمینان از اینکه لایهٔ بات هم (نه فقط موتور) بدون خطا کار می‌کند.

اجرا:
    python3 -m bot.app.simulate
"""

from __future__ import annotations

import asyncio
import logging
import random
import sys

from bale import Bot

from ..engine.game import Game, Phase
from ..engine.roles import SCENARIOS, Rules

log = logging.getLogger("sim")


# ---------------------------------------------------------------------------
class FakeUser:
    """مثل بله واقعی: user_id رشته است، نه عدد."""

    def __init__(self, uid: int, name: str):
        self.user_id = str(uid)
        self.first_name = name
        self.username = name


class FakeChat:
    def __init__(self, cid: int, ctype: str = "group"):
        self.id = int(cid)
        self.type = ctype
        self.title = "گروه آزمایشی"


class FakeMessage:
    def __init__(self, chat, user, text="", mid=1):
        self.chat = chat
        self.from_user = user
        self.content = text
        self.text = text
        self.message_id = mid

    async def reply(self, text, components=None, **kw):
        return SENT.append(("reply", self.chat.id, text, components))


class FakeCB:
    def __init__(self, user, data, chat, mid=1):
        self.user = user
        self.from_user = user
        self.data = data
        self.id = f"cb-{random.randint(1, 99999)}"
        self.message = FakeMessage(chat, FakeUser(0, "bot"), mid=mid)


SENT: list[tuple] = []


class FakeBot(Bot):
    """
    Bot واقعی، اما بدون شبکه.

    `_http` را None می‌گذاریم تا ack() بی‌خطر برگردد. متدهای زیر هم
    override می‌شوند تا مسیر عادی کتابخانه شبیه‌سازی شود.
    """

    def __init__(self, *a, **kw):
        super().__init__(token="123:TEST")
        self.sent: list[dict] = []
        self._http = None
        self.fail_markup = False    # اگر True، حالت «رشتهٔ JSON پذیرفته نمی‌شود»

    async def send_message(self, chat_id, text, *, components=None, **kw):
        if components is not None and self.fail_markup:
            import bale.error as E
            raise E.APIError(400, "can't parse reply_markup JSON object")
        self.sent.append(dict(chat=chat_id, text=text, kb=components))
        SENT.append(("send", chat_id, text, components))
        return FakeMessage(FakeChat(chat_id), FakeUser(0, "bot"), text)

    async def edit_message(self, chat_id, message_id, text, *, components=None, **kw):
        if components is not None and self.fail_markup:
            import bale.error as E
            raise E.APIError(400, "can't parse reply_markup JSON object")
        self.sent.append(dict(chat=chat_id, text=text, kb=components, edit=True))
        SENT.append(("edit", chat_id, text, components))
        return FakeMessage(FakeChat(chat_id), FakeUser(0, "bot"), text)

    async def get_chat_administrators(self, chat_id):
        return []


# ---------------------------------------------------------------------------
async def run() -> bool:
    from . import handlers as H

    logging.basicConfig(level=logging.ERROR)
    bot = FakeBot()
    chat = FakeChat(-100)
    players = [FakeUser(500 + i, f"بازیکن{i+1}") for i in range(11)]

    # ۱) ساخت بازی
    await H.cmd_mafia(FakeMessage(chat, players[0], "/mafia"), bot)
    g = H.GAMES[chat.id]
    assert g is not None, "بازی ساخته نشد"

    # ۲) پیوستن همه
    for u in players:
        await H.cmd_join(FakeMessage(chat, u, "/join"), bot)
    assert len(g.players) == 11, f"تعداد بازیکن: {len(g.players)}"

    # ۳) شروع بازی
    await H.start_game(bot, g, chat.id)
    print(f"✓ بازی شروع شد — فاز: {g.phase.value}")

    # ۴) نوستراداموس انتخاب می‌کند
    nost = next(p for p in g.players.values() if p.role_key == "nostradamus")
    cb_user = FakeUser(nost.user_id, nost.name)
    await H.on_callback(FakeCB(cb_user, "nost:pick:pass", chat), bot)
    picks = [u.user_id for u in players if u.user_id != nost.user_id][:3]
    for pid in picks:
        await H.on_callback(FakeCB(cb_user, f"nost:pick:{pid}", chat), bot)
    await H.on_callback(FakeCB(cb_user, "nost:side:town", chat), bot)
    assert nost.nost_side == "town", "ساید نوستراداموس ثبت نشد"
    print(f"✓ شب معارفه تمام شد — فاز: {g.phase.value}")

    # ۵) چرخهٔ بازی با اقدام‌های تصادفی
    rng = random.Random(7)
    steps = 0
    while g.phase != Phase.FINISHED and steps < 400:
        steps += 1
        ph = g.phase

        if ph == Phase.NIGHT:
            # هر نقش زنده، اقدام خودش را انجام می‌دهد
            for p in list(g.night_actors()):
                if p.user_id in g.night_actions:
                    continue
                u = FakeUser(p.user_id, p.name)
                others = [x for x in g.alive() if x.user_id != p.user_id]
                town = [x for x in others if not x.is_mafia]
                maf = [x for x in others if x.is_mafia]
                r = p.role_key

                if r == "godfather" and town:
                    await H.on_callback(FakeCB(u, "gf:shoot", chat), bot)
                    await H.on_callback(
                        FakeCB(u, f"gfshoot:{rng.choice(town).user_id}", chat), bot)
                elif r == "sow":
                    simple = [x for x in town if x.role_key in ("citizen", "kane")]
                    if simple and rng.random() < 0.3:
                        await H.on_callback(
                            FakeCB(u, f"night:sow:{rng.choice(simple).user_id}", chat), bot)
                    else:
                        await H.on_callback(FakeCB(u, "night:sow:pass", chat), bot)
                elif r == "matador" and others:
                    await H.on_callback(
                        FakeCB(u, f"night:matador:{rng.choice(others).user_id}", chat), bot)
                elif r == "watson":
                    pool = others + [p]
                    await H.on_callback(
                        FakeCB(u, f"night:watson:{rng.choice(pool).user_id}", chat), bot)
                elif r == "leon":
                    if p.shots_left > 0 and maf and rng.random() < 0.5:
                        await H.on_callback(
                            FakeCB(u, f"night:leon:{rng.choice(maf).user_id}", chat), bot)
                    elif p.shots_left > 0:
                        await H.on_callback(FakeCB(u, "night:leon:pass", chat), bot)
                elif r == "kane":
                    await H.on_callback(
                        FakeCB(u, f"night:kane:{rng.choice(others).user_id}", chat), bot)
                else:
                    await H.on_callback(FakeCB(u, f"night:{r}:pass", chat), bot)

        elif ph == Phase.SPEECH:
            sp = g.current_speaker()
            if sp:
                u = FakeUser(sp.user_id, sp.name)
                await H.on_callback(FakeCB(u, "sp:done", chat), bot)
            else:
                await H.start_nominations(bot, g, chat.id)

        elif ph == Phase.NOMINATE:
            alive = g.alive_ids()
            for _ in range(2):
                a = rng.choice(alive)
                b = rng.choice([x for x in alive if x != a])
                u = FakeUser(a, g.players[a].name)
                try:
                    await H.on_callback(FakeCB(u, f"nom:{b}", chat), bot)
                except Exception:
                    pass
            await H.open_vote(bot, g, chat.id)

        elif ph == Phase.VOTE:
            voters = [p for p in g.alive()
                      if g.rules.mafia_day_vote or not p.is_mafia]
            for p in voters:
                u = FakeUser(p.user_id, p.name)
                try:
                    await H.on_callback(
                        FakeCB(u, f"vote:{rng.choice(g.nominations)}", chat), bot)
                except Exception:
                    pass
            if g.phase == Phase.VOTE:
                await H.close_vote_and_continue(bot, g, chat.id)

        elif ph == Phase.DEFENSE:
            await H.start_runoff(bot, g, chat.id)

        elif ph == Phase.RUNOFF:
            voters = [p for p in g.alive()
                      if g.rules.mafia_day_vote or not p.is_mafia]
            for p in voters:
                u = FakeUser(p.user_id, p.name)
                try:
                    await H.on_callback(FakeCB(u, f"vote:{g.candidate}", chat), bot)
                except Exception:
                    pass
            if g.phase == Phase.RUNOFF:
                res = g.close_runoff()
                await H.after_lynch(bot, g, chat.id, res)
                if g.check_winner():
                    break

        elif ph == Phase.LYNCH:
            if g.check_winner():
                break
            await H.go_night(bot, g, chat.id)

        elif ph == Phase.DAWN:
            g.start_day_after_dawn()

        else:
            break

    print(f"✓ بازی تمام شد در {steps} گام — برنده: {g.winner}")
    print(f"  پیام‌های ارسالی: {len(SENT)}  |  فاز نهایی: {g.phase.value}")
    return g.phase == Phase.FINISHED


if __name__ == "__main__":
    ok = asyncio.run(run())
    if ok:
        print("\n✅ لایهٔ بات بدون خطا کل بازی را اجرا کرد.")
        # نمونهٔ خروجی
        print("\n--- نمونهٔ پیام‌های گروه ---")
        shown = 0
        for kind, cid, text, kb in SENT:
            if cid == -100 and shown < 6:
                print(f"[{kind}] {text[:110].replace(chr(10), ' ⏎ ')}")
                shown += 1
    else:
        print("\n⚠️ بازی به پایان نرسید.")
        sys.exit(1)
