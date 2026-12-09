#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
experiments.py — مجموعهٔ نهایی آزمایش‌های شبیه‌سازی برای گزارش مافیا
=====================================================================

همهٔ پارامترهای مدل صریح و قابل بازتولید هستند. هر آزمایش خروجی CSV در data/
می‌دهد. اجرا:

    python3 experiments.py
"""

import csv
import importlib
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mafia_sim as M

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def write(name, rows):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"  ✓ {name}  ({len(rows)} rows)")


# ---------------------------------------------------------------------------
# A) اعتبارسنجی در برابر جدول مرجع
# ---------------------------------------------------------------------------
REF = [(7, 1, 37.50), (9, 1, 45.31), (11, 1, 50.78), (12, 1, 63.06),
       (12, 2, 35.21), (13, 1, 54.88), (15, 2, 30.50), (20, 3, 30.66)]


def exp_validation():
    rows = []
    for n, m, ref in REF:
        r = M.simulate(n, m, 0.0, bandwagon=0.0, mafia_vote=False,
                       start_night=True, kill_prob=0.5, games=8000)
        rows.append({
            "n_players": n, "n_mafia": m,
            "reference_town_pct": ref,
            "model_town_pct": r["town_win"],
            "diff_pts": round(r["town_win"] - ref, 2),
        })
    return rows


# ---------------------------------------------------------------------------
# B) حساسیت به «قواعد میز» — همان ترکیب، قواعد مختلف
# ---------------------------------------------------------------------------
def exp_rule_sensitivity():
    rows = []
    configs = [
        ("پایهٔ مرجع (شروع شب، اکثریت ساده)", dict(start_night=True, kill_prob=1.0,
                                                mafia_vote=False, strict_majority=False)),
        ("شروع بازی با روز", dict(start_night=False, kill_prob=1.0,
                               mafia_vote=False, strict_majority=False)),
        ("مافیا هم رأی می‌دهد", dict(start_night=True, kill_prob=1.0,
                                mafia_vote=True, strict_majority=False)),
        ("اکثریت مطلق لازم است", dict(start_night=True, kill_prob=1.0,
                                mafia_vote=False, strict_majority=True)),
        ("روزِ بی‌اعدام (kill_prob=0.5)", dict(start_night=True, kill_prob=0.5,
                                         mafia_vote=False, strict_majority=False)),
        ("همه‌چیز سخت‌گیرانه", dict(start_night=False, kill_prob=0.5,
                              mafia_vote=True, strict_majority=True)),
    ]
    for label, kw in configs:
        for (n, m) in ((11, 3), (15, 4)):
            r = M.simulate(n, m, 0.0, bandwagon=0.25, games=10000, **kw)
            rows.append({
                "rules": label, "n": n, "m": m,
                "town_win": r["town_win"], "mafia_win": r["mafia_win"],
                "mean_days": r["mean_days"],
            })
    return rows


# ---------------------------------------------------------------------------
# C) منحنی مهارت — دو تفسیر از «مهارت»
# ---------------------------------------------------------------------------
def exp_skill():
    """skill=اعتقاد هر شهروند به «دیده‌ام مافیاست»؛
       skill_target='any'  → پراکنده روی مافیاها (نویز جناحی)
       skill_target='voted'→ همه به همان یک مافیا (هم‌گرایی/اجماع)"""
    rows = []
    for st in ("any", "voted"):
        for n in (9, 11, 13, 15):
            m = max(1, round(n * 0.25))
            for s in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
                r = M.simulate(n, m, s, skill_target=st, games=8000)
                rows.append({"n": n, "m": m, "skill": s, "targeting": st,
                             "town_win": r["town_win"], "mafia_win": r["mafia_win"]})
    return rows


# ---------------------------------------------------------------------------
# D) قاعدهٔ حذف
# ---------------------------------------------------------------------------
def exp_voting():
    rows = []
    for v in ("plurality", "majority", "abstain"):
        for n in (9, 11, 15):
            m = max(1, round(n * 0.25))
            r = M.simulate(n, m, 0.40, voting=v, games=8000)
            rows.append({"n": n, "m": m, "voting": v, "town_win": r["town_win"],
                         "mafia_win": r["mafia_win"]})
    return rows


# ---------------------------------------------------------------------------
# E) کارآگاه
# ---------------------------------------------------------------------------
def exp_detective():
    rows = []
    for n in (9, 11, 13):
        m = max(1, round(n * 0.25))
        r = M.simulate(n, m, 0.35, detective=False, games=8000)
        rows.append({"n": n, "m": m, "trust": "—", "town_win": r["town_win"]})
        for c in (0.4, 0.7, 1.0):
            r = M.simulate(n, m, 0.35, detective=True, credibility=c, games=8000)
            rows.append({"n": n, "m": m, "trust": c, "town_win": r["town_win"]})
    return rows


# ---------------------------------------------------------------------------
# F) گله‌ای‌شدن
# ---------------------------------------------------------------------------
def exp_bandwagon():
    rows = []
    for w in (0.0, 0.2, 0.4, 0.6):
        for n in (11, 15):
            m = max(1, round(n * 0.25))
            r = M.simulate(n, m, 0.40, bandwagon=w, games=8000)
            rows.append({"n": n, "m": m, "bandwagon": w, "town_win": r["town_win"]})
    return rows


# ---------------------------------------------------------------------------
# G) نسبت مافیا
# ---------------------------------------------------------------------------
def exp_ratio():
    rows = []
    for n in (11, 15):
        for m in range(1, n // 2):
            r = M.simulate(n, m, 0.40, games=6000)
            rows.append({"n": n, "m": m, "town_win": r["town_win"],
                         "mafia_win": r["mafia_win"]})
    return rows


if __name__ == "__main__":
    t0 = time.time()
    print("[A] validation vs published reference table")
    write("a_validation.csv", exp_validation())
    print(f"    {time.time()-t0:.0f}s")

    print("[B] rule sensitivity")
    write("b_rule_sensitivity.csv", exp_rule_sensitivity())
    print(f"    {time.time()-t0:.0f}s")

    print("[C] skill curve")
    write("c_skill.csv", exp_skill())
    print(f"    {time.time()-t0:.0f}s")

    print("[D] voting rules")
    write("d_voting.csv", exp_voting())

    print("[E] detective")
    write("e_detective.csv", exp_detective())

    print("[F] bandwagon")
    write("f_bandwagon.csv", exp_bandwagon())

    print("[G] mafia ratio")
    write("g_ratio.csv", exp_ratio())

    print(f"\nDone in {time.time()-t0:.0f}s")
