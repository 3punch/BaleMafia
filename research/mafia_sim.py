#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mafia_sim.py — موتور شبیه‌سازی مونت‌کارلوی بازی مافیا
======================================================

مدل در یک نگاه
--------------
n بازیکن و m مافیا. مافیا همدیگر را می‌شناسد؛ شهر هیچ‌کس را نمی‌شناسد.

* شب:   مافیا یک شهروند را حذف می‌کند (با احتمال kill_prob اعدام روز هم انجام می‌شود).
* روز:  هر شهروند با احتمال p یک مافیا را هدف می‌گیرد، وگرنه یک بازیکن زندهٔ
        تصادفی (که خودش هم ممکن است مافیا باشد). پارامتر w «گله‌ای‌شدن» است:
        با این احتمال، رأی‌دهنده به نامزد پیشتاز می‌پیوندد.
* مافیا: در حالت پیش‌فرض رأی روز نمی‌دهد (مطابق جدول مرجع)؛ با mafia_vote=True
        همهٔ مافیاها هماهنگ به یک هدف رأی می‌دهند.
* تساوی: نامزدی که «آخر» روی میز رفته اخراج می‌شود (قاعدهٔ رایج میز ایرانی).
* قاعدهٔ اعدام: plurality (اکثریت نسبی) | majority (اکثریت مطلق) | abstain (بدون اعدام).
* کارآگاه (اختیاری): هر شب یک نفر را استعلام می‌گیرد؛ شهر با احتمال credibility
        به اطلاعات او باور می‌کند.

پارامترهای کلیدی run_game / simulate
------------------------------------
n, m            تعداد بازیکن و مافیا
skill           p — مهارت ادراکی شهروندان (۰ = رأی تصادفی)
bandwagon       w — تمایل به همرأیی با پیشتاز
voting          "plurality" | "majority" | "abstain"
detective       حضور کارآگاه؛ credibility = اعتماد شهر به او
mafia_vote      رأی‌دادن مافیا در روز
start_night     شروع بازی با شب (به‌جای روز)
kill_prob       احتمال اینکه در یک روز اعدامی انجام شود
skill_target    "any" (تشخیص پراکنده) | "voted" (هم‌گرایی روی یک مافیا)

بازتولید کامل نتایج گزارش:
    python3 experiments.py       # هفت آزمایش → data/*.csv
    python3 make_charts.py       # نمودارها → charts/*.svg

این فایل عمداً هیچ وابستگی خارجی ندارد (فقط کتابخانهٔ استاندارد پایتون).
"""

import csv
import os
import random
import statistics
from collections import Counter

SEED = 1986  # سال تولد بازی؛ برای بازتولیدپذیری
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def run_game(rng, n, m, skill, voting="plurality", bandwagon=0.25,
             detective=False, credibility=0.7, mafia_vote=True,
             tie_random=False, strict_majority=False, start_night=False,
             kill_prob=1.0, skill_target="any", max_days=200):
    """یک بازی کامل. برمی‌گرداند: (برنده، تعداد روزها، تعداد اخراج‌های اشتباه)."""
    players = list(range(n))
    mafia = set(rng.sample(players, m))
    alive = set(players)
    investigated = set()
    days = 0
    town_lynched = 0   # شهروندانی که اشتباهاً اخراج شدند

    def maf_alive(): return {p for p in alive if p in mafia}
    def town_alive(): return alive - mafia

    night_first = start_night
    while days < max_days:
        days += 1
        # ------------- اگر بازی با شب شروع شود، اول شلیک شب ---------------
        if night_first:
            night_first = False
            T0 = town_alive()
            if not T0:
                return "mafia", days, town_lynched
            v = rng.choice(sorted(T0))
            alive.discard(v)
            if not maf_alive():
                return "town", days, town_lynched
            if len(maf_alive()) >= len(alive - mafia):
                return "mafia", days, town_lynched
        M, T = maf_alive(), town_alive()
        if not M:
            return "town", days, town_lynched
        if len(M) >= len(T):
            return "mafia", days, town_lynched

        # ---------------- رأی شهروندان (پراکنده) ----------------
        votes = Counter()
        # «سیگنال» کارآگاه: مجموعهٔ مافیاهایی که افشا شده‌اند
        exposed = set()
        if detective and investigated:
            for p in list(investigated):
                if p in mafia and rng.random() < credibility:
                    exposed.add(p)
        exposed -= {p for p in exposed if p not in alive}

        order = list(T)
        rng.shuffle(order)
        for p in order:
            others = sorted(alive - {p})
            if exposed and rng.random() < 0.85:
                target = rng.choice(sorted(exposed))
            elif rng.random() < skill and M:
                if skill_target == "voted":
                    # مهارتِ رأی‌گیری: تجمیع روی مافیایی که کمترین رأی را دارد
                    low = min(M, key=lambda x: (votes[x], x))
                    target = low
                else:
                    # مهارتِ تشخیص: هر شهروند مستقلاً یک مافیا را «می‌بیند»
                    target = rng.choice(sorted(M))
            else:
                # رأی «بی‌مهارت»: یک بازیکن زندهٔ تصادفی — می‌تواند مافیا هم باشد
                target = rng.choice(others) if others else p
            # گله‌ای‌شدن
            if votes and rng.random() < bandwagon:
                top = votes.most_common(1)[0][0]
                target = top
            votes[target] += 1

        # ---------------- رأی هماهنگ مافیا ----------------
        if mafia_vote and votes:
            leader = votes.most_common(1)[0][0]
            if leader in mafia:
                options = sorted(T)
                scoop = max(options, key=lambda x: (votes[x], rng.random())) if options else leader
            else:
                scoop = leader
            for _ in M:
                votes[scoop] += 1

        # ---------------- قاعدهٔ حذف ----------------
        if votes:
            top_votes = max(votes.values())
            no_lynch = (strict_majority and not (top_votes * 2 > len(alive))) \
                or rng.random() > kill_prob
            top = [p for p, v in votes.items() if v == top_votes]
            if no_lynch:
                target = None
            elif tie_random:
                # قرعه بین نامزدهای دارای حداکثر رأی
                target = rng.choice(top)
            else:
                # قاعدهٔ رایج میز ایرانی: در تساوی، «آخرین» نامزدی که روی میز
                # رفته (آخرین کسی که به شمارش رأی رسیده) اخراج می‌شود.
                target = next(p for p in reversed(list(votes)) if votes[p] == top_votes)
            eliminate = target is not None
            if voting == "abstain":
                eliminate = False
            elif voting == "majority":
                eliminate = top_votes * 2 > len(alive)
            if eliminate and target is not None:
                alive.discard(target)
                investigated.discard(target)
                if target not in mafia:
                    town_lynched += 1
                if not maf_alive():
                    return "town", days, town_lynched
                if len(maf_alive()) >= len(alive - mafia):
                    return "mafia", days, town_lynched

        # ---------------- شب ----------------
        T = town_alive()
        if not T:
            return "mafia", days, town_lynched
        victim = rng.choice(sorted(T))
        alive.discard(victim)
        investigated.discard(victim)
        if not maf_alive():
            return "town", days, town_lynched
        if len(maf_alive()) >= len(alive - mafia):
            return "mafia", days, town_lynched

        # ---------------- استعلام کارآگاه ----------------
        if detective:
            cands = sorted(alive - investigated)
            if cands:
                investigated.add(rng.choice(cands))

    return "draw", days, town_lynched


# ---------------------------------------------------------------------------
def simulate(n, m, skill, voting="plurality", bandwagon=0.25,
             detective=False, credibility=0.7, mafia_vote=True,
             tie_random=False, strict_majority=False, start_night=False,
             kill_prob=1.0, skill_target="any", games=6000, seed=SEED):
    rng = random.Random(seed)
    wins = Counter()
    lens, wrongs = [], []
    for _ in range(games):
        w, d, t = run_game(rng, n, m, skill, voting, bandwagon, detective,
                           credibility, mafia_vote, tie_random,
                           strict_majority, start_night, kill_prob, skill_target)
        wins[w] += 1
        lens.append(d)
        wrongs.append(t)
    return {
        "n": n, "m": m,
        "skill": round(skill, 3),
        "voting": voting,
        "bandwagon": bandwagon,
        "detective": int(detective),
        "credibility": credibility if detective else "",
        "games": games,
        "town_win": round(100 * wins["town"] / games, 2),
        "mafia_win": round(100 * wins["mafia"] / games, 2),
        "draw": round(100 * wins["draw"] / games, 2),
        "mean_days": round(statistics.mean(lens), 2),
        "town_lynched_per_game": round(statistics.mean(wrongs), 2),
    }


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("اعتبارسنجی مدل در برابر جدول مرجع (مافیاویکی):\n")
    refs = [(7, 1, 37.50), (9, 1, 45.31), (11, 1, 50.78), (12, 1, 63.06),
            (12, 2, 35.21), (13, 1, 54.88), (15, 2, 30.50), (20, 3, 30.66)]
    errs = []
    for n, m, ref in refs:
        r = simulate(n, m, 0.0, bandwagon=0.0, mafia_vote=False,
                     start_night=True, kill_prob=0.5, games=8000)
        d = r["town_win"] - ref
        errs.append(abs(d))
        print(f"  n={n:2d} m={m}   مدل={r['town_win']:5.1f}٪   مرجع={ref:5.2f}٪   "
              f"اختلاف={d:+5.1f}")
    print(f"\nمیانگین خطای مطلق: {sum(errs)/len(errs):.2f} واحد درصد")
    print("برای اجرای همهٔ آزمایش‌ها: python3 experiments.py")
