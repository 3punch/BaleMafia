#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""نمودارهای SVG از دادهٔ نهایی (فقط کتابخانهٔ استاندارد + SVG دست‌ساز)."""
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
OUT = os.path.join(HERE, "charts")
os.makedirs(OUT, exist_ok=True)

INK = "#15141c"
MUTED = "#6f6d7e"
GRID = "#ece9f2"
AXIS = "#ccc6d9"
CRIMSON = "#a92a30"
BLUE = "#1d5fa8"
TEAL = "#0d7d70"
GOLD = "#a9761a"
PLUM = "#6a3d8f"
GREY = "#b3adc0"
FONT = "Vazirmatn, 'Segoe UI', Tahoma, sans-serif"


def read(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Chart:
    def __init__(self, w=800, h=460, pad=(92, 54, 34, 76)):
        self.w, self.h = w, h
        self.pl, self.pt, self.pr, self.pb = pad
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
            f'font-family="{FONT}">'
            f'<rect width="100%" height="100%" fill="#ffffff"/>'
        ]

    # ---------------- primitives ----------------
    def rect(self, x, y, w, h, fill, rx=0, op=1):
        self.parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w,0):.1f}" '
                          f'height="{max(h,0):.1f}" rx="{rx}" fill="{fill}" opacity="{op}"/>')

    def line(self, x1, y1, x2, y2, stroke, width=1, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                          f'stroke="{stroke}" stroke-width="{width}"{d}/>')

    def text(self, x, y, s, size=12, fill=INK, anchor="start", weight=400, op=1):
        self.parts.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
                          f'text-anchor="{anchor}" font-weight="{weight}" opacity="{op}">'
                          f'{esc(s)}</text>')

    def path(self, pts, stroke, width=2.7):
        if len(pts) < 2:
            return
        d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        self.parts.append(f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="{width}" '
                          f'stroke-linejoin="round" stroke-linecap="round"/>')

    def dot(self, x, y, color, r=4.4):
        self.parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{color}" '
                          f'stroke="#fff" stroke-width="1.8"/>')

    # ---------------- scaffolding ----------------
    def px(self, v, lo, hi):
        return self.pl + (v - lo) / (hi - lo) * (self.w - self.pr - self.pl)

    def py(self, v, lo, hi):
        y0 = self.h - self.pb
        return y0 - (v - lo) / (hi - lo) * (y0 - self.pt)

    def axes(self, ylo, yhi, yticks, ylabel="", xlo=0, xhi=1, xticks=None,
             xlabel="", pct=True):
        x0, y0, x1 = self.pl, self.h - self.pb, self.w - self.pr
        for t in yticks:
            yy = self.py(t, ylo, yhi)
            self.line(x0, yy, x1, yy, GRID, 1)
            self.text(x0 - 12, yy + 4, f"{t:g}٪" if pct else f"{t:g}", 11.5, MUTED, "end")
        if xticks:
            for t in xticks:
                self.text(self.px(t, xlo, xhi), y0 + 22,
                          f"{t:g}" if not isinstance(t, str) else t, 11.5, MUTED, "middle")
        self.line(x0, y0, x1, y0, AXIS, 1.4)
        self.line(x0, y0, x0, self.pt, AXIS, 1.4)
        if ylabel:
            cy = (self.pt + y0) / 2
            self.parts.append(f'<text x="20" y="{cy:.1f}" font-size="12" fill="{MUTED}" '
                              f'text-anchor="middle" transform="rotate(-90 20 {cy:.1f})">'
                              f'{esc(ylabel)}</text>')
        if xlabel:
            self.text((x0 + x1) / 2, self.h - 14, xlabel, 12, MUTED, "middle")

    def legend_row(self, items, y=20, x=None, col=None):
        x = self.pl if x is None else x
        if col is None:
            col = max(96, (self.w - self.pl - self.pr) / max(1, len(items)))
        for i, (label, color) in enumerate(items):
            xx = x + i * col
            if xx + 24 > self.w - 10:
                break
            self.line(xx, y - 4, xx + 20, y - 4, color, 3.4)
            self.text(xx + 27, y, label, 11.2, INK, "start")

    def hline_50(self, label="خط تعادل ۵۰٪", ylo=0, yhi=100):
        yy = self.py(50, ylo, yhi)
        self.line(self.pl, yy, self.w - self.pr, yy, "#9d97ae", 1.2, "6 4")
        tw = len(label) * 6.4 + 12
        self.rect(self.pl + 2, yy - 15, tw, 14, "#ffffff", 3, 0.95)
        self.text(self.pl + 8, yy - 4, label, 10, "#8d87a0", "start")

    def save(self, name):
        self.parts.append("</svg>")
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            f.write("\n".join(self.parts))
        print("  ✓", name)


# ===========================================================================
def chart_timeline():
    events = [
        (1986, "زادگاه بازی؛ دانشگاه مسکو"), (1991, "ورود به آمریکا"),
        (1997, "نسخهٔ «گرگینه»"), (2001, "دهکدهٔ گرگ‌ها"), (2006, "مقالهٔ براوزمن"),
        (2010, "محبوب در درهٔ سیلیکون"), (2016, "Among Us"),
        (2019, "«شهروند و مافیا»"), (2020, "«شب‌های مافیا»"), (2023, "«پدرخوانده»"),
        (2024, "عامل‌های زبانی"),
    ]
    iran = {2019, 2020, 2023}
    c = Chart(w=1040, h=300, pad=(70, 46, 44, 46))
    y = 150
    c.line(90, y, 960, y, "#ded8e8", 3)
    for i, (yr, label) in enumerate(events):
        x = 90 + (yr - 1984) / (2026 - 1984) * 862
        up = i % 2 == 0
        col = CRIMSON if yr in iran else PLUM
        c.dot(x, y, col, 5.6)
        ly = y - 46 if up else y + 62
        c.line(x, y, x, ly - 20 if up else ly - 24, "#d5cfe1", 1)
        c.text(x, ly, str(yr), 12.5, INK, "middle", 700)
        c.text(x, ly + 18, label, 10.3, MUTED, "middle")
    c.legend_row([("جهانی", PLUM), ("ایران", CRIMSON)], y=20, col=60)
    c.save("timeline.svg")


def chart_rule_sensitivity():
    rows = read("b_rule_sensitivity.csv")
    labels = []
    for r in rows:
        if r["rules"] not in labels:
            labels.append(r["rules"])
    short = {
        "پایهٔ مرجع (شروع شب، اکثریت ساده)": "شروع با شب، اکثریت ساده",
        "شروع بازی با روز": "شروع با روز",
        "مافیا هم رأی می‌دهد": "رأی مافیا در روز",
        "اکثریت مطلق لازم است": "اکثریت مطلق لازم",
        "روزِ بی‌اعدام (kill_prob=0.5)": "نصف روزها بی‌اعدام",
        "همه‌چیز سخت‌گیرانه": "همه سخت‌گیرانه",
    }
    c = Chart(w=940, h=470, pad=(70, 56, 34, 132))
    c.axes(0, 100, [0, 25, 50, 75, 100], "درصد برد شهروندان")
    n_cat = len(labels)
    bandwidth = (c.w - c.pl - c.pr) / n_cat
    bw = 26
    for i, lab in enumerate(labels):
        cx = c.pl + bandwidth * (i + 0.5)
        for j, (n, col) in enumerate((("11", BLUE), ("15", TEAL))):
            r = next(r for r in rows if r["rules"] == lab and r["n"] == n)
            val = float(r["town_win"])
            top = c.py(val, 0, 100)
            x = cx - bw - 3 + j * (bw + 6)
            c.rect(x, top, bw, c.py(0, 0, 100) - top, col, 4)
            c.text(x + bw / 2, top - 6, f"{val:.1f}" if val < 10 else f"{val:.0f}",
                   9.6, INK, "middle", 700)
        c.text(cx, c.h - c.pb + 46, short.get(lab, lab), 10.4, INK, "middle")
    c.legend_row([("۱۱ بازیکن / ۳ مافیا", BLUE), ("۱۵ بازیکن / ۴ مافیا", TEAL)],
                 y=20, col=150)
    c.save("rule_sensitivity.svg")


def chart_skill():
    rows = read("c_skill.csv")
    c = Chart(w=900, h=480, pad=(92, 56, 150, 76))
    c.axes(0, 100, [0, 25, 50, 75, 100], "درصد برد شهروندان",
           xlo=0.15, xhi=0.95, xticks=[0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9],
           xlabel="مهارت ادراکی شهروندان (p)")
    c.hline_50()
    colors = [BLUE, TEAL, GOLD, "#8a6d3b"]
    for target, dash in (("any", None), ("voted", "6 5")):
        for i, n in enumerate((9, 11, 13, 15)):
            pts = [(c.px(float(r["skill"]), 0.15, 0.95), c.py(float(r["town_win"]), 0, 100))
                   for r in sorted([x for x in rows if int(x["n"]) == n
                                    and x["targeting"] == target],
                                   key=lambda z: float(z["skill"]))]
            c.path(pts, colors[i], 2.2 if dash else 2.8)
            if dash:
                c.parts[-1] = c.parts[-1].replace("/>", ' stroke-dasharray="6 5"/>', 1)
            else:
                for x, y in pts:
                    c.dot(x, y, colors[i], 3.6)
    # legend: two blocks
    for i, n in enumerate((9, 11, 13, 15)):
        yy = c.pt + 6 + i * 19
        c.line(c.w - 132, yy, c.w - 112, yy, colors[i], 3)
        c.text(c.w - 106, yy + 4, f"{n} بازیکن", 10.8, INK)
    for j, (label, dash) in enumerate((("تشخیص پراکندهٔ مافیا", None),
                                       ("هم‌گرایی روی یک مافیا", True))):
        yy = c.pt + 110 + j * 20
        x0 = c.w - 132
        c.line(x0, yy, x0 + 20, yy, AXIS, 2.6)
        if dash:
            c.parts[-1] = c.parts[-1].replace("/>", ' stroke-dasharray="5 4"/>', 1)
        c.text(x0 + 27, yy + 4, label, 10.2, MUTED)
    c.save("skill_curve.svg")


def chart_detective():
    rows = read("e_detective.csv")
    c = Chart(w=800, h=440, pad=(86, 56, 34, 78))
    c.axes(0, 70, [0, 20, 40, 60], "درصد برد شهروندان")
    series = [("—", "بدون کارآگاه", GREY), ("0.4", "اعتماد کم", GOLD),
              ("0.7", "اعتماد متوسط", TEAL), ("1.0", "اعتماد کامل", BLUE)]
    ns = [9, 11, 13]
    bw, gap = 44, 8
    x = c.pl + 24
    for n in ns:
        start = x
        for key, _, col in series:
            r = next(r for r in rows if int(r["n"]) == n and
                     (r["trust"] == key or (key == "—" and r["trust"] == "—")))
            val = float(r["town_win"])
            top = c.py(val, 0, 70)
            c.rect(x, top, bw, c.py(0, 0, 70) - top, col, 5)
            c.text(x + bw / 2, top - 7, f"{val:.0f}", 10.4, INK, "middle", 700)
            x += bw + gap
        c.text((start + x - gap) / 2, c.h - c.pb + 44, f"{n} بازیکن", 11.5, INK, "middle", 700)
        x += 28
    c.legend_row([(s[1], s[2]) for s in series], y=20, col=118)
    c.save("detective.svg")


def chart_ratio():
    rows = read("g_ratio.csv")
    c = Chart(w=830, h=440, pad=(86, 56, 34, 76))
    c.axes(0, 100, [0, 25, 50, 75, 100], "درصد برد شهروندان",
           xlo=0.5, xhi=6.5, xticks=[1, 2, 3, 4, 5, 6], xlabel="تعداد مافیا")
    c.hline_50()
    for n, col in (("11", BLUE), ("15", TEAL)):
        pts = [(c.px(int(r["m"]), 0.5, 6.5), c.py(float(r["town_win"]), 0, 100))
               for r in rows if r["n"] == n]
        c.path(pts, col)
        for x, y in pts:
            c.dot(x, y, col, 4)
    c.legend_row([("۱۱ بازیکن", BLUE), ("۱۵ بازیکن", TEAL)], y=20, col=104)
    c.save("ratio.svg")


def chart_bandwagon():
    rows = read("f_bandwagon.csv")
    c = Chart(w=800, h=430, pad=(86, 56, 34, 76))
    c.axes(0, 55, [0, 10, 20, 30, 40, 50], "درصد برد شهروندان",
           xlo=0, xhi=0.65, xticks=[0, 0.2, 0.4, 0.6],
           xlabel="احتمال همرأی‌شدن با نامزدِ پیشتاز")
    for n, col in (("11", BLUE), ("15", TEAL)):
        pts = [(c.px(float(r["bandwagon"]), 0, 0.65), c.py(float(r["town_win"]), 0, 55))
               for r in rows if r["n"] == n]
        c.path(pts, col)
        for x, y in pts:
            c.dot(x, y, col, 4)
    c.legend_row([("۱۱ بازیکن", BLUE), ("۱۵ بازیکن", TEAL)], y=20, col=104)
    c.save("bandwagon.svg")


def chart_voting():
    rows = read("d_voting.csv")
    c = Chart(w=800, h=430, pad=(86, 56, 34, 78))
    c.axes(0, 100, [0, 25, 50, 75, 100], "درصد برد شهروندان")
    names = {"plurality": "اکثریت نسبی", "majority": "اکثریت مطلق", "abstain": "بدون اعدام"}
    cols = {"plurality": BLUE, "majority": GOLD, "abstain": CRIMSON}
    ns = ["9", "11", "15"]
    bw, gap = 56, 8
    x = c.pl + 30
    for n in ns:
        start = x
        for v in ("plurality", "majority", "abstain"):
            r = next(r for r in rows if r["n"] == n and r["voting"] == v)
            val = float(r["town_win"])
            top = c.py(val, 0, 100)
            c.rect(x, top, bw, c.py(0, 0, 100) - top, cols[v], 5)
            c.text(x + bw / 2, top - 7, f"{val:.0f}", 10.4, INK, "middle", 700)
            x += bw + gap
        c.text((start + x - gap) / 2, c.h - c.pb + 44, f"{n} بازیکن", 11.5, INK, "middle", 700)
        x += 30
    c.legend_row([(names[k], cols[k]) for k in ("plurality", "majority", "abstain")],
                 y=20, col=126)
    c.save("voting_rules.svg")


def chart_composition():
    """ترکیب سایدها در سناریوهای رایج ایرانی (بر پایهٔ ۱۱ یا ۱۲ بازیکن)."""
    scenarios = [
        ("کلاسیک ۹ نفره", 7, 2, 0),
        ("کلاسیک ۱۱ نفره", 8, 3, 0),
        ("بازپرس (شهروند و مافیا)", 7, 3, 0),
        ("پدرخوانده ۱۱ نفره", 6, 4, 1),
        ("مذاکره ۱۲ نفره", 7, 4, 1),
    ]
    c = Chart(w=900, h=430, pad=(258, 58, 40, 66))
    c.axes(0, 13, [], "", xlo=0, xhi=13,
           xticks=[0, 2, 4, 6, 8, 10, 12], xlabel="تعداد بازیکنان هر ساید")
    row_h = 50
    y = c.pt + 4
    for name, town, maf, ind in scenarios:
        x = c.pl
        for cnt, col in ((town, TEAL), (maf, CRIMSON), (ind, PLUM)):
            if cnt == 0:
                continue
            w = c.px(cnt, 0, 13) - c.px(0, 0, 13)
            c.rect(x, y, w - 2, row_h - 16, col, 4)
            c.text(x + (w - 2) / 2, y + (row_h - 16) / 2 + 4.5, str(cnt),
                   11.5, "#fff", "middle", 700)
            x += w
        c.text(c.pl - 14, y + (row_h - 16) / 2 + 4.5, name, 11, INK, "end", 600)
        y += row_h
    c.legend_row([("شهروند", TEAL), ("مافیا", CRIMSON), ("مستقل", PLUM)],
                 y=22, col=96)
    c.save("composition.svg")


def chart_validation():
    rows = read("a_validation.csv")
    c = Chart(w=800, h=440, pad=(86, 56, 34, 84))
    c.axes(0, 70, [0, 20, 40, 60], "درصد برد شهروندان")
    labels = [f"{r['n_players']}ن/{r['n_mafia']}م" for r in rows]
    n = len(rows)
    bw = min(40, (c.w - c.pl - c.pr) / n - 14)
    step = (c.w - c.pl - c.pr) / n
    for i, r in enumerate(rows):
        cx = c.pl + step * (i + 0.5)
        ref = float(r["reference_town_pct"])
        mod = float(r["model_town_pct"])
        c.rect(cx - bw - 2, c.py(ref, 0, 70), bw, c.py(0, 0, 70) - c.py(ref, 0, 70),
               GREY, 4)
        c.rect(cx + 2, c.py(mod, 0, 70), bw, c.py(0, 0, 70) - c.py(mod, 0, 70), BLUE, 4)
        c.text(cx, c.h - c.pb + 42, labels[i], 10.4, INK, "middle")
    c.legend_row([("جدول مرجع منتشرشده", GREY), ("مدل ما", BLUE)], y=20, col=136)
    c.text(c.pl, c.h - 16, "برچسب: تعداد بازیکن / تعداد مافیا", 10.6, MUTED)
    c.save("validation.svg")


if __name__ == "__main__":
    chart_timeline()
    chart_rule_sensitivity()
    chart_skill()
    chart_detective()
    chart_ratio()
    chart_bandwagon()
    chart_voting()
    chart_validation()
    chart_composition()
    print("→", OUT)
