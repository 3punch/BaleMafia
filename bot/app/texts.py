# -*- coding: utf-8 -*-
"""texts.py — همهٔ متن‌های فارسی بات در یک جا (برای ویرایش آسان)."""

from __future__ import annotations

from ..engine.roles import ROLES, Rules, Scenario, Side

BOT_NAME = "مافیا"

# ---------------------------------------------------------------------------
WELCOME = """🎭 **به بازی مافیا خوش آمدی**

اینجا شهر است؛ و چند نفر از اهالی، مافیا هستند.
کارت نقش تو مخفیانه برایت فرستاده می‌شود.

برای شروع، من را به یک **گروه** اضافه کن و در گروه بنویس:
`/mafia`

یا برای پیوستن به بازیِ در حال ثبت‌نام، روی دکمهٔ «پیوستن» بزن.
"""


HELP = """📖 **راهنما**

**شروع بازی**
`/mafia` — ساخت بازی جدید در گروه (فقط ادمین گروه)
`/join` — پیوستن به بازی در حال ثبت‌نام
`/leave` — انصراف پیش از شروع
`/start` — شروع بازی توسط سازنده (وقتی همه حاضرند)

**در جریان بازی**
`/me` — کارت نقش و وضعیت خودت
`/status` — وضعیت کلی بازی و بازیکنان زنده
`/vote` — رأی دادن (در فاز رأی‌گیری)
`/pass` — رد کردن نوبت صحبت

**قواعد**
• روز: صحبت نوبتی، بعد نامزدی و رأی‌گیری.
• شب: مافیا یک نفر را می‌زند؛ نقش‌های شهر توانایی خودشان را دارند.
• اگر همهٔ مافیاها حذف شوند، **شهر** برنده است.
• اگر تعداد مافیا با شهر برابر شود، **مافیا** برنده است.

⚠️ همهٔ کارت‌ها و اقدام‌های شب **خصوصی** فرستاده می‌شوند.
گرداننده در این بازی، خودِ بات است — هیچ‌کس نقش‌ها را نمی‌داند.
"""


RULES_ADMIN = """⚙️ **تنظیم قواعد میز**

این‌ها بیشتر از هر مهارتی روی نتیجهٔ بازی اثر دارند.
یک گزینه را انتخاب کن تا تغییر کند. بعد از تغییر، تنظیمات روی بازیِ **بعدی** اثر می‌کند.

{settings}
"""


_l = {"plurality": "اکثریت نسبی", "majority": "اکثریت مطلق", "none": "بدون اعدام"}


def rules_block(rules: Rules) -> str:
    def mark(ok: bool) -> str:
        return "🟢" if ok else "🔴"

    l = _l
    return "\n".join([
        f"{mark(not rules.start_night)} **شروع با روز** — "
        f"{'روز' if not rules.start_night else 'شب'}",
        f"{mark(rules.lynch_threshold == 'plurality')} **قاعدهٔ اعدام** — "
        f"{_l[rules.lynch_threshold]}",
        f"{mark(not rules.mafia_day_vote)} **رأی مافیا در روز** — "
        f"{'ندارد' if not rules.mafia_day_vote else 'دارد'}",
        f"{mark(rules.allow_challenge)} **سیستم چالش 🤏** — "
        f"{'فعال' if rules.allow_challenge else 'غیرفعال'}",
        f"🕐 **زمان صحبت** — {rules.speech_seconds} ثانیه",
        f"🕐 **زمان چالش** — {rules.challenge_seconds} ثانیه",
        f"👁 **افشای نقش پس از مرگ** — "
        f"{'بله' if rules.reveal_on_death else 'خیر'}",
    ])


# ---------------------------------------------------------------------------
def card_text(player, game) -> str:
    """کارت نقش خصوصی."""
    r = player.role
    side_fa = {"town": "🌿 شهر", "mafia": "🔪 مافیا", "neutral": "🔮 مستقل"}[r.side.value]
    lines = [
        f"{r.emoji} **{r.name}**",
        f"ساید: {side_fa}   |   صندلی: {player.seat}",
        "",
        f"_{r.short}_",
        "",
        r.description,
    ]
    if r.key == "godfather" and player.vest:
        lines.append("\n🛡 جلیقه: ۱ (فقط در برابر اولین تیر لئون)")
    if r.key == "leon":
        lines.append(f"\n🎯 تیر باقی‌مانده: {player.shots_left}  |  🛡 جلیقه: {player.vest}")
    if r.key == "watson":
        lines.append(f"\n🩹 سیو خودتان: {'مصرف شده' if player.self_save_used else 'آماده'}")

    if r.side == Side.MAFIA:
        mates = [p for p in game.mafia_team() if p.user_id != player.user_id]
        if mates:
            lines.append("\n👥 **هم‌تیمی‌ها:** " + "، ".join(
                f"{m.name} (#{m.seat} · {m.role.name})" for m in mates))
        else:
            lines.append("\n👥 هم‌تیمی زنده‌ای نداری.")
    return "\n".join(lines)


def lobby_text(game) -> str:
    sc = game.scenario
    lines = [
        f"🎭 **{sc.name}**",
        f"_{sc.description}_",
        "",
        f"👥 ظرفیت: **{len(game.players)}/{game.max_players}**",
        f"⚖️ ترکیب: {sc.label()}",
        "",
        "**بازیکنان:**",
    ]
    if game.players:
        lines += [f"  {p.seat}. {p.name}" for p in game.players.values()]
    else:
        lines.append("  — هیچ‌کس هنوز نیست —")
    lines += [
        "",
        "برای پیوستن، روی دکمهٔ «پیوستن» بزن یا `/join` بنویس.",
        "سازنده با `/start` بازی را شروع می‌کند.",
    ]
    return "\n".join(lines)


def dawn_text(report: dict, game) -> str:
    lines = [f"☀️ **صبح روز {game.day}**", ""]
    if report["deaths"]:
        lines.append("💀 **کشته‌های امشب:** " + "، ".join(report["deaths"]))
        if game.rules.reveal_on_death:
            for name in report["deaths"]:
                pl = next((p for p in game.players.values()
                           if p.display() == name), None)
                if pl and pl.revealed_side:
                    side_fa = "مافیا" if pl.revealed_side == "mafia" else "شهروند"
                    lines.append(f"   ↳ نقش {name}: **{side_fa}**")
    else:
        lines.append("🌿 **امشب هیچ‌کس کشته نشد.**")
    if report["revived"]:
        lines.append("🕯 **بازگشته:** " + "، ".join(report["revived"]))
    for m in report["messages"]:
        lines.append(f"• {m}")
    lines += ["", f"👥 زنده: {len(game.alive())} نفر", "",
              "حالا نوبت صحبت است. 🗣"]
    return "\n".join(lines)


def lynch_text(result: dict, game) -> str:
    if result["result"] == "lynched":
        p = game.players[result["target"]]
        side_fa = "🔪 **مافیا**" if p.is_mafia else "🌿 **شهروند**"
        lines = [
            f"⚖️ **{p.display()} با رأی شهر اعدام شد.**",
            "",
            f"نقش او: {side_fa} — {p.role.name}",
        ]
        if p.role_key == "nostradamus" and p.nost_side:
            lines.append(f"او ساید {'مافیا' if p.nost_side == 'mafia' else 'شهر'} را انتخاب کرده بود.")
        return "\n".join(lines)

    reasons = {
        "no_majority": "آرا به حد نصاب نرسید.",
        "no_votes": "هیچ رأی معتبری ثبت نشد.",
        "tie_none": "آرا مساوی شد و قرعه اجرا نشد.",
        "no_lynch_rule": "قاعدهٔ میز «بدون اعدام» است.",
    }
    return f"⚖️ **امروز کسی اعدام نشد.**\n{reasons.get(result['result'], '')}".strip()


def night_prompt(actor, game) -> str:
    r = actor.role_key
    alive = [p for p in game.alive() if p.user_id != actor.user_id]
    names = "، ".join(f"{p.name}(#{p.seat})" for p in alive)
    maf = [p for p in alive if p.is_mafia]

    prompts = {
        "godfather": (
            "🎩 **پدرخوانده بیدار شو**\n\n"
            "هدف شلیک امشب را انتخاب کن — یا از «حس ششم» استفاده کن.\n"
            "⚠️ اگر حس ششم را انتخاب کنی، امشب شلیکی انجام نمی‌شود.\n\n"
            f"بازیکنان زنده: {names}"
        ),
        "sow": (
            "💼 **ساول گودمن بیدار شو**\n\n"
            "اگر می‌خواهی یک شهروند ساده را بخری، هدف را انتخاب کن.\n"
            "⚠️ در شبی که می‌خری، تیمت شلیک ندارد. یک‌بار در کل بازی.\n\n"
            f"شهروندان زنده: {names}"
        ),
        "matador": (
            "🤺 **ماتادور بیدار شو**\n\n"
            "توانایی شب یک بازیکن را برای امشب بگیر.\n"
            "⚠️ دو شب متوالی نمی‌توانی یک نفر را انتخاب کنی.\n\n"
            f"بازیکنان زنده: {names}"
        ),
        "watson": (
            "🩺 **دکتر واتسون بیدار شو**\n\n"
            "امشب چه کسی را سیو می‌کنی؟\n\n"
            f"بازیکنان زنده: {names}\n"
            "خودت هم در لیست هستی."
        ),
        "leon": (
            "🎯 **لئون حرفه‌ای بیدار شو**\n\n"
            f"تیر باقی‌مانده: **{actor.shots_left}**\n"
            "اگر می‌خواهی شلیک کنی هدف را انتخاب کن.\n"
            "⚠️ شلیک اشتباه به شهروند، خودت را حذف می‌کند.\n\n"
            f"بازیکنان زنده: {names}"
        ),
        "kane": (
            "📰 **هم‌شهری کین بیدار شو**\n\n"
            "یک‌بار در کل بازی می‌توانی یک مافیا را افشا کنی.\n"
            "⚠️ اگر درست باشد، شب بعد با تیر غیب کشته می‌شوی.\n\n"
            f"بازیکنان زنده: {names}"
        ),
        "constantine": (
            "🕯 **کنستانتین بیدار شو**\n\n"
            "می‌توانی یک بار یک بازیکن حذف‌شده را به بازی برگردانی.\n\n"
            + ("حذف‌شدگان: " + "، ".join(
                p.name for p in game.players.values()
                if not p.alive and not p.revealed_side
                and p.death_cause not in ("sixth", "kane")) if any(
                not p.alive for p in game.players.values()) else "هیچ‌کس قابل بازگشت نیست.")
        ),
    }
    return prompts.get(r, f"🌙 شب است. نوبت تو نیست.")


def winner_text(game) -> str:
    if game.winner == "mafia":
        head = "🔪 **مافیا برنده شد.**\nشهر سقوط کرد."
    elif game.winner == "draw":
        reason = getattr(game, "draw_reason", "") or "بازی به نتیجه نرسید"
        head = f"🤝 **تساوی — بدون برنده.**\n{reason}"
    else:
        head = "🌿 **شهر برنده شد.**\nهمهٔ مافیاها حذف شدند."

    lines = [head, ""]
    if game.winner and game.players:
        nost = next((p for p in game.players.values()
                     if p.role_key == "nostradamus"), None)
        if nost and nost.nost_side:
            ok = nost.nost_side == game.winner
            lines.append(
                f"🔮 نوستراداموس ساید **{'مافیا' if nost.nost_side == 'mafia' else 'شهر'}** "
                f"را انتخاب کرده بود → {'برنده' if ok else 'بازنده'}."
            )
            lines.append("")
    lines.append("**نقش‌های همهٔ بازیکنان:**")
    for p in sorted(game.players.values(), key=lambda x: x.seat):
        state = "زنده" if p.alive else "حذف"
        side_fa = {"town": "شهر", "mafia": "مافیا", "neutral": "مستقل"}[p.side.value]
        lines.append(f"  {p.seat}. {p.name} — {p.role.emoji} {p.role.name} "
                     f"({side_fa}) · {state}")
    return "\n".join(lines)


def status_text(game) -> str:
    lines = [f"📊 **وضعیت بازی — روز {game.day}**", ""]
    mafia_n = len([p for p in game.alive() if p.is_mafia])
    lines.append(f"👥 زنده: **{len(game.alive())}** نفر "
                 f"({len(game.players) - len(game.alive())} نفر حذف‌شده)")
    if game.phase.value in ("dawn", "speech", "nominate", "vote", "defense",
                            "runoff", "lynch"):
        lines.append(f"🔪 مافیا: نامعلوم")
    lines += ["", "**بازیکنان:**"]
    for p in sorted(game.players.values(), key=lambda x: x.seat):
        icon = "🟢" if p.alive else "⚫"
        lines.append(f"  {icon} {p.seat}. {p.name}")
    return "\n".join(lines)
