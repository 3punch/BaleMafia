# -*- coding: utf-8 -*-
"""
config.py — خواندن تنظیمات از محیط یا فایل .env
===============================================

ترتیب اولویت:
  ۱) متغیرهای محیطی
  ۲) فایل .env کنار همین پکیج (یا در ریشهٔ پروژه)
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path | None = None) -> None:
    """یک .env ساده (KEY=VALUE) را بدون نیاز به کتابخانهٔ اضافی می‌خواند."""
    candidates = [path] if path else [ROOT / ".env", Path.cwd() / ".env"]
    for p in candidates:
        if p and p.exists():
            for raw in p.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                os.environ.setdefault(k, v)
            return


@dataclass
class Config:
    token: str
    log_level: str = "INFO"
    # پیش‌فرض‌های بازی (قابل تغییر با دکمه‌های «قواعد میز»)
    default_scenario: str = "godfather"

    @classmethod
    def from_env(cls) -> "Config":
        load_dotenv()
        return cls(
            token=os.getenv("BALE_TOKEN", "").strip(),
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
            default_scenario=os.getenv("DEFAULT_SCENARIO", "godfather"),
        )

    def validate(self) -> None:
        if not self.token:
            raise SystemExit(
                "⚠️  BALE_TOKEN تنظیم نشده است.\n"
                "   ۱) در بله به @BotFather پیام بده و /newbot بزن.\n"
                "   ۲) توکن را در فایل .env بگذار:  BALE_TOKEN=123:ABC\n"
            )
        if ":" not in self.token:
            raise SystemExit("⚠️  توکن معتبر نیست (باید شامل «:» باشد).")
