# -*- coding: utf-8 -*-
"""keyboards.py — دکمه‌های شیشه‌ای بله."""

from __future__ import annotations

from bale import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb

from ..engine.roles import ROLES
from ..engine.game import Game, Phase


def kb(*rows) -> Kb:
    """چیدن دکمه‌ها در ردیف‌های جداگانه (add بدون row همه را یک ردیف می‌چیند)."""
    k = Kb()
    for ri, r in enumerate(rows, start=1):
        for b in r:
            k.add(b, row=ri)
    return k


# ---------------------------------------------------------------------------
def lobby(game: Game) -> Kb:
    rows = [[
        Btn("🎭 پیوستن", callback_data="join"),
        Btn("🚪 خروج", callback_data="leave"),
    ]]
    if len(game.players) == game.max_players:
        rows.append([Btn("✅ شروع بازی", callback_data="start")])
    rows.append([Btn("📖 قواعد", callback_data="help")])
    return kb(*rows)


def admin_menu() -> Kb:
    return kb(
        [Btn("⚙️ قواعد میز", callback_data="admin:rules"),
         Btn("🎬 سناریو", callback_data="admin:scenario")],
        [Btn("🎭 ساخت بازی جدید", callback_data="admin:new")],
    )


def rules(rules_obj) -> Kb:
    lynch = {"plurality": "اکثریت نسبی", "majority": "اکثریت مطلق",
             "none": "بدون اعدام"}[rules_obj.lynch_threshold]
    return kb(
        [Btn(f"شروع: {'شب' if rules_obj.start_night else 'روز'}",
             callback_data="rule:start_night")],
        [Btn(f"اعدام: {lynch}", callback_data="rule:lynch")],
        [Btn(f"رأی مافیا: {'دارد' if rules_obj.mafia_day_vote else 'ندارد'}",
             callback_data="rule:mafia_vote")],
        [Btn(f"چالش: {'فعال' if rules_obj.allow_challenge else 'خاموش'}",
             callback_data="rule:challenge")],
        [Btn(f"صحبت: {rules_obj.speech_seconds} ثانیه",
             callback_data="rule:speech")],
        [Btn(f"افشای نقش: {'بله' if rules_obj.reveal_on_death else 'خیر'}",
             callback_data="rule:reveal")],
        [Btn("🔙 بازگشت", callback_data="admin:back")],
    )


def scenario_menu() -> Kb:
    return kb(
        [Btn("🎩 پدرخوانده (۱۱ نفره)", callback_data="scenario:godfather")],
        [Btn("🌿 کوچک (۹ نفره)", callback_data="scenario:small")],
        [Btn("🏙 بزرگ (۱۳ نفره)", callback_data="scenario:big")],
        [Btn("🔙 بازگشت", callback_data="admin:back")],
    )


# ---------------------------------------------------------------------------
def targets(prefix: str, game: Game, exclude: set[int] | None = None,
            only_mafia: bool = False, include_self_id: int | None = None) -> Kb:
    """دکمه برای انتخاب هدف."""
    exclude = exclude or set()
    rows, row = [], []
    for p in sorted(game.alive(), key=lambda x: x.seat):
        if p.user_id in exclude:
            continue
        if only_mafia and not p.is_mafia:
            continue
        row.append(Btn(f"{p.seat} · {p.name}", callback_data=f"{prefix}:{p.user_id}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    if include_self_id is not None:
        me = game.players[include_self_id]
        rows.append([Btn(f"🩺 خودم ({me.seat})", callback_data=f"{prefix}:{me.user_id}")])
    rows.append([Btn("⏭ رد کردن", callback_data=f"{prefix}:pass")])
    return kb(*rows)


def night_none() -> Kb:
    return kb([Btn("⏭ امشب کاری نمی‌کنم", callback_data="night:pass")])


def godfather_choice(game: Game) -> Kb:
    return kb(
        [Btn("🔪 شلیک شب", callback_data="gf:shoot")],
        [Btn("👁 حس ششم", callback_data="gf:sixth")],
    )


def sixth_roles(prefix: str = "sixth") -> Kb:
    """انتخاب نقش حدسی برای حس ششم (فقط نقش‌های قابل حضور)."""
    keys = ["godfather", "sow", "matador", "mafia", "watson", "citizen",
            "leon", "kane", "constantine", "nostradamus"]
    rows, row = [], []
    for k in keys:
        r = ROLES[k]
        row.append(Btn(f"{r.emoji} {r.name}", callback_data=f"{prefix}:{k}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([Btn("🔙 بازگشت", callback_data="gf:back")])
    return kb(*rows)


def nomination(game: Game, everyone_kb: bool = False) -> Kb:
    rows, row = [], []
    for p in sorted(game.alive(), key=lambda x: x.seat):
        if p.user_id in game.nominations:
            continue
        row.append(Btn(f"🎯 {p.name}", callback_data=f"nom:{p.user_id}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([Btn("✅ پایان نامزدی و رأی‌گیری", callback_data="nom:done")])
    return kb(*rows)


def vote(game: Game) -> Kb:
    rows, row = [], []
    for uid in game.nominations:
        p = game.players[uid]
        row.append(Btn(f"🗳 {p.name}", callback_data=f"vote:{uid}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([Btn("📊 نمایش آرا", callback_data="vote:tally")])
    return kb(*rows)


def speak() -> Kb:
    return kb(
        [Btn("✅ صحبتم تمام", callback_data="sp:done")],
        [Btn("🤏 چالش", callback_data="sp:challenge")],
    )


def defense(candidate_id: int) -> Kb:
    return kb([Btn("🗣 دفاعیه تمام شد", callback_data="def:done")])


def join_any() -> Kb:
    return kb([Btn("🎭 پیوستن به بازی", callback_data="join")])
