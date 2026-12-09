# -*- coding: utf-8 -*-
"""
roles.py — تعریف سایدها، نقش‌ها و سناریوها
==========================================

سناریوی «پدرخوانده» (بر پایهٔ نسخهٔ فیلم‌نت / ۱۱ نفره)، با قواعد قابل تنظیم.

نکتهٔ پژوهشی: طبق شبیه‌سازی گزارش (بخش ۸٫۴)، ترکیب ۱۱ نفره با ۳ مافیا
تقریباً همیشه به مافیا می‌رسد (۱۴٪ برد شهر). این سناریو با ۴ مافیا،
۱ نقش مستقل و ۶ شهروند اجرا می‌شود و برای متعادل‌سازی، «هم‌شهری کین» و
«لئون» را دارد که هر دو در بیدارباش شب اثر واقعی دارند.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Side(str, Enum):
    TOWN = "town"
    MAFIA = "mafia"
    NEUTRAL = "neutral"


# ---------------------------------------------------------------------------
# نقش‌ها
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Role:
    key: str
    name: str                 # نام فارسی روی کارت
    side: Side
    emoji: str
    short: str                # توضیح یک‌خطی روی کارت
    night_order: int = 99     # ترتیب بیدار شدن در شب (۰ = شب معارفه)
    reveal_on_death: bool = True
    description: str = ""

    @property
    def is_mafia(self) -> bool:
        return self.side == Side.MAFIA


ROLES: dict[str, Role] = {
    # ---------------------------- مافیا ----------------------------
    "godfather": Role(
        key="godfather", name="پدرخوانده", side=Side.MAFIA, emoji="🎩",
        short="رهبر مافیا؛ هر شب شلیک یا «حس ششم»",
        night_order=10,
        description=(
            "تعیین‌کنندهٔ شلیک شب. یک جلیقه دارد (از اولین شلیک لئون در امان است). "
            "با «حس ششم» می‌تواند به‌جای شلیک، نقش یک بازیکن را حدس بزند؛ "
            "اگر درست باشد، آن بازیکن «سلاخی» می‌شود — حتی با سیو دکتر — و همان شب "
            "توانایی‌اش را از دست می‌دهد. استعلام او در چشم هم‌شهری کین، مافیایی است."
        ),
    ),
    "sow": Role(
        key="sow", name="ساول گودمن", side=Side.MAFIA, emoji="💼",
        short="می‌تواند یک شهروند ساده را «بخرد»",
        night_order=14,
        description=(
            "پس از خروج یک هم‌تیمی، یک‌بار در کل بازی می‌تواند یک شهروند ساده را "
            "بخرد و به مافیای ساده تبدیل کند. در شبی که می‌خرد، مافیا شلیک ندارد."
        ),
    ),
    "matador": Role(
        key="matador", name="ماتادور", side=Side.MAFIA, emoji="🤺",
        short="توانایی شب یک بازیکن را می‌دزدد",
        night_order=13,
        description=(
            "هر شب یک بازیکن را نشان می‌دهد و توانایی شب او را در همان شب می‌گیرد. "
            "دو شب متوالی نمی‌تواند یک نفر را نشان دهد."
        ),
    ),
    "mafia": Role(
        key="mafia", name="مافیای ساده", side=Side.MAFIA, emoji="🔪",
        short="هم‌تیمی‌ها را می‌شناسد؛ توانایی ویژه ندارد",
        night_order=15,
        description="در شب با تیم بیدار می‌شود، در بحث و رأی مثل بقیه شرکت می‌کند.",
    ),

    # ---------------------------- شهر ----------------------------
    "watson": Role(
        key="watson", name="دکتر واتسون", side=Side.TOWN, emoji="🩺",
        short="هر شب یک نفر را سیو می‌کند",
        night_order=30,
        description=(
            "هر شب یک بازیکن را از تیر مافیا نجات می‌دهد. یک‌بار در کل بازی می‌تواند "
            "خودش را سیو کند. سیو روی «حس ششم» و «تیر غیب» اثر ندارد."
        ),
    ),
    "citizen": Role(
        key="citizen", name="شهروند ساده", side=Side.TOWN, emoji="🧑",
        short="سلاحش استدلال و رأی است",
        description="توانایی شبانه ندارد؛ قدرت واقعی‌اش گفتار و رأی روز است.",
    ),
    "leon": Role(
        key="leon", name="لئون حرفه‌ای", side=Side.TOWN, emoji="🎯",
        short="دو شلیک شبانه دارد",
        night_order=40,
        description=(
            "دو تیر دارد. اگر به مافیا بزند، آن بازیکن حذف می‌شود؛ اگر اشتباه به "
            "شهروند بزند، خودش کشته می‌شود. یک جلیقه دارد (از یک شلیک مافیا در امان است)."
        ),
    ),
    "kane": Role(
        key="kane", name="هم‌شهری کین", side=Side.TOWN, emoji="📰",
        short="یک‌بار می‌تواند یک مافیا را افشا کند",
        night_order=50,
        description=(
            "یک‌بار در کل بازی یک نفر را نشان می‌دهد؛ اگر مافیا باشد، گرداننده "
            "صبح روز بعد ساید او را اعلام می‌کند و هم‌شهری کین شبِ بعد با «تیر غیب» "
            "کشته می‌شود (دکتر نمی‌تواند نجاتش دهد). اگر اشتباه باشد، قابلیت می‌سوزد."
        ),
    ),
    "constantine": Role(
        key="constantine", name="کنستانتین", side=Side.TOWN, emoji="🕯️",
        short="یک‌بار یک بازیکن حذف‌شده را برمی‌گرداند",
        night_order=60,
        description=(
            "یک‌بار در کل بازی یک بازیکن حذف‌شده را به بازی برمی‌گرداند. "
            "نقش‌های افشاشده، سلاخی‌شده با حس ششم، و قربانیان تیر غیب قابل بازگشت نیستند."
        ),
    ),

    # ---------------------------- مستقل ----------------------------
    "nostradamus": Role(
        key="nostradamus", name="نوستراداموس", side=Side.NEUTRAL, emoji="🔮",
        short="سایدش را خودش انتخاب می‌کند و برایش بازی می‌کند",
        night_order=0,
        description=(
            "شب معارفه سه بازیکن را انتخاب می‌کند؛ گرداننده تعداد مافیا در آن سه نفر "
            "را می‌گوید و او باید پیش‌بینی کند کدام ساید برنده می‌شود. از آن پس برای "
            "برد آن ساید بازی می‌کند، بدون آنکه کسی بداند کدام سمت است. "
            "شلیک شب روی او اثر ندارد؛ فقط با رأی روز، حس ششم، یا تیر غیب بیرون می‌رود."
        ),
    ),
}


# ---------------------------------------------------------------------------
# سناریوها
# ---------------------------------------------------------------------------
@dataclass
class Scenario:
    key: str
    name: str
    description: str
    roles: list[str]

    def composition(self) -> dict[str, int]:
        c: dict[str, int] = {}
        for k in self.roles:
            c[k] = c.get(k, 0) + 1
        return c

    def side_counts(self) -> dict[Side, int]:
        out = {Side.TOWN: 0, Side.MAFIA: 0, Side.NEUTRAL: 0}
        for k in self.roles:
            out[ROLES[k].side] += 1
        return out

    def label(self) -> str:
        """خلاصهٔ ترکیب برای نمایش، مثلاً: ۶ شهروند · ۴ مافیا · ۱ مستقل"""
        s = self.side_counts()
        return (f"{s[Side.TOWN]} شهروند · {s[Side.MAFIA]} مافیا"
                + (f" · {s[Side.NEUTRAL]} مستقل" if s[Side.NEUTRAL] else ""))


SCENARIOS: dict[str, Scenario] = {
    # ۱۱ نفره — نسخهٔ اصلی «پدرخوانده»
    "godfather": Scenario(
        key="godfather",
        name="پدرخوانده (۱۱ نفره)",
        description="سناریوی اصلی: پدرخوانده، ساول گودمن، ماتادور و یک مافیای ساده "
                    "در برابر دکتر واتسون، لئون، هم‌شهری کین، کنستانتین و شهروندان — "
                    "به‌همراه نوستراداموس.",
        roles=[
            "godfather", "sow", "matador", "mafia",
            "watson", "leon", "kane", "constantine",
            "citizen", "citizen",
            "nostradamus",
        ],
    ),

    # ۹ نفره — نسخهٔ کوتاه برای میزهای کوچک
    "small": Scenario(
        key="small",
        name="کوچک (۹ نفره)",
        description="تعادلِ سالم برای میز جمع‌وجورتر: ۲ مافیا، ۲ شهروند ساده، "
                    "دکتر، لئون و نوستراداموس.",
        roles=["godfather", "mafia", "watson", "leon", "citizen", "citizen",
               "citizen", "citizen", "nostradamus"],
    ),

    # ۱۳ نفره — نسخهٔ بزرگ‌تر
    "big": Scenario(
        key="big",
        name="بزرگ (۱۳ نفره)",
        description="برای گروه‌های پرجمعیت: مافیای بیشتر، شهروندان بیشتر.",
        roles=[
            "godfather", "sow", "matador", "mafia",
            "watson", "leon", "kane", "constantine",
            "citizen", "citizen", "citizen", "citizen",
            "nostradamus",
        ],
    ),
}


# ---------------------------------------------------------------------------
# قواعد میز — همه قابل تنظیم
# ---------------------------------------------------------------------------
@dataclass
class Rules:
    """
    طبق یافته‌های شبیه‌سازی، این‌ها بیشتر از هر «مهارت بازیکنان» روی برد اثر دارند.
    مقادیر پیش‌فرض روی «میز متعادل» تنظیم شده‌اند.
    """
    # چرخه
    start_night: bool = False            # شبیه‌سازی: شروع با شب ≈ نصف‌کردن شانس شهر
    speech_seconds: int = 30             # زمان هر نوبت صحبت
    challenge_seconds: int = 15          # زمان چالش خارج از نوبت
    allow_challenge: bool = True         # سیستم چالش 🤏
    max_days: int = 12                   # سقف روزها (جلوگیری از بازی بی‌پایان)

    # رأی و اعدام
    lynch_threshold: str = "plurality"   # plurality | majority | none
    mafia_day_vote: bool = False         # شبیه‌سازی: True بازی را نابود می‌کند
    tie_rule: str = "last"               # last (آخرین نامزد) | random | none
    defense_seconds: int = 45            # فرصت دفاعیه
    runoff: bool = True                  # اگر نفری به حد نصاب نرسید، رأی دوم

    # اختیاری
    reveal_on_death: bool = True         # نقش کشته‌ها اعلام شود؟
    mafia_private_chat: bool = True      # گروه خصوصی مافیا در شب
    chaos_mode: bool = False             # در ۳ نفر آخر، بحث آزاد

    def summary(self) -> str:
        t = {"plurality": "اکثریت نسبی", "majority": "اکثریت مطلق",
             "none": "بدون اعدام"}[self.lynch_threshold]
        parts = [
            f"شروع {'شب' if self.start_night else 'روز'}",
            f"اعدام: {t}",
            f"رأی مافیا در روز: {'دارد' if self.mafia_day_vote else 'ندارد'}",
            f"صحبت {self.speech_seconds} ثانیه",
        ]
        if self.allow_challenge:
            parts.append(f"چالش {self.challenge_seconds} ثانیه")
        if self.chaos_mode:
            parts.append("حالت هرج‌ومرج")
        return " · ".join(parts)
