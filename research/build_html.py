#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_html.py — تبدیل گزارش مارک‌داون به یک HTML مستقل و آفلاین.

* فونت وزیرمتن به‌صورت base64 داخل فایل جاسازی می‌شود.
* نمودارهای SVG به‌صورت درون‌خطی (inline) قرار می‌گیرند تا فایل تک‌تکه باشد.
* خروجی: index.html در ریشهٔ پوشهٔ research
"""
import base64
import html
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "mafia-report-fa.md")
OUT = os.path.join(HERE, "index.html")


# ---------------------------------------------------------------------------
# فونت
# ---------------------------------------------------------------------------
def font_face(name, file):
    path = os.path.join(HERE, file)
    if not os.path.exists(path):
        return ""
    b64 = base64.b64encode(open(path, "rb").read()).decode()
    return (f"@font-face{{font-family:'{name}';font-weight:{name.split('-')[-1] if False else 400};"
            f"src:url(data:font/woff2;base64,{b64}) format('woff2');font-display:swap;}}")


def fonts_css():
    css = []
    for f, w in (("Vazirmatn-Regular.woff2", 400), ("Vazirmatn-Medium.woff2", 500),
                 ("Vazirmatn-Bold.woff2", 700), ("Vazirmatn-Black.woff2", 900)):
        p = os.path.join(HERE, f)
        if os.path.exists(p):
            b64 = base64.b64encode(open(p, "rb").read()).decode()
            css.append(f"@font-face{{font-family:'Vazirmatn';font-weight:{w};font-style:normal;"
                       f"src:url(data:font/woff2;base64,{b64}) format('woff2');font-display:swap;}}")
    return "\n".join(css)


# ---------------------------------------------------------------------------
# مارک‌داون → HTML (زیرمجموعهٔ کوچک ولی دقیق)
# ---------------------------------------------------------------------------
def inline_md(t):
    t = html.escape(t, quote=False)
    # لینک‌ها
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)",
               r'<a href="\2" target="_blank" rel="noopener">\1</a>', t)
    # پررنگ
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    # کد
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    # ایتالیک با *...*
    t = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<em>\1</em>", t)
    return t


def split_row(line):
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    # احترام به `|` داخل بک‌تیک
    parts, buf, in_code = [], "", False
    for ch in line:
        if ch == "`":
            in_code = not in_code
            buf += ch
        elif ch == "|" and not in_code:
            parts.append(buf.strip())
            buf = ""
        else:
            buf += ch
    parts.append(buf.strip())
    return parts


def convert(md):
    lines = md.split("\n")
    out, i = [], 0
    n = len(lines)
    footnotes = []

    while i < n:
        line = lines[i]

        # --- خام HTML (مثل <div dir="ltr"> و <br>) ---
        if re.match(r"^\s*<[a-zA-Z/]", line):
            block = [line]
            i += 1
            while i < n and lines[i].strip():
                block.append(lines[i])
                i += 1
            out.append("\n".join(block))
            continue

        # --- بلوک کد ---
        if line.startswith("```"):
            lang = line[3:].strip()
            i += 1
            code = []
            while i < n and not lines[i].startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            out.append(f'<pre dir="ltr"><code>{html.escape(chr(10).join(code))}</code></pre>')
            continue

        # --- تیترها ---
        m = re.match(r"^(#{1,4})\s+(.*)$", line)
        if m:
            lvl = len(m.group(1))
            txt = m.group(2).strip()
            anchor = re.sub(r"[^\w\u0600-\u06FF]+", "-", txt).strip("-")[:60]
            if lvl == 1:
                out.append(f'<h1 id="{anchor}">{inline_md(txt)}</h1>')
            else:
                out.append(f'<h{lvl} id="{anchor}">{inline_md(txt)}</h{lvl}>')
            i += 1
            continue

        # --- خط جداکننده ---
        if re.match(r"^---+\s*$", line):
            out.append('<hr>')
            i += 1
            continue

        # --- تصویر ---
        m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)\s*$", line)
        if m:
            alt, src = m.group(1), m.group(2)
            path = os.path.join(HERE, src)
            if os.path.exists(path):
                svg = open(path, encoding="utf-8").read()
                svg = svg.replace("<svg ", '<svg class="chart" ', 1)
                out.append(f'<figure>{svg}<figcaption>{inline_md(alt)}</figcaption></figure>')
            i += 1
            continue

        # --- جدول ---
        if line.strip().startswith("|") and i + 1 < n and \
                re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            header = split_row(line)
            i += 2
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append(split_row(lines[i]))
                i += 1
            th = "".join(f"<th>{inline_md(c)}</th>" for c in header)
            trs = []
            for r in rows:
                tds = "".join(f"<td>{inline_md(c)}</td>" for c in r)
                trs.append(f"<tr>{tds}</tr>")
            out.append('<div class="tbl"><table><thead><tr>'
                       + th + "</tr></thead><tbody>" + "".join(trs)
                       + "</tbody></table></div>")
            continue

        # --- نقل قول ---
        if line.startswith(">"):
            q = []
            while i < n and lines[i].startswith(">"):
                q.append(lines[i].lstrip(">").strip())
                i += 1
            out.append("<blockquote>" + inline_md(" ".join(q)) + "</blockquote>")
            continue

        # --- لیست شماره‌دار ---
        if re.match(r"^\d+\.\s+", line):
            items = []
            while i < n and re.match(r"^\d+\.\s+", lines[i]):
                items.append(re.sub(r"^\d+\.\s+", "", lines[i]))
                i += 1
                # ادامهٔ پاراگراف داخل آیتم
                while i < n and lines[i].startswith("   ") and lines[i].strip():
                    items[-1] += " " + lines[i].strip()
                    i += 1
            out.append("<ol>" + "".join(f"<li>{inline_md(x)}</li>" for x in items) + "</ol>")
            continue

        # --- لیست نشانه‌دار ---
        if re.match(r"^[-*]\s+", line):
            items = []
            while i < n and re.match(r"^[-*]\s+", lines[i]):
                items.append(re.sub(r"^[-*]\s+", "", lines[i]))
                i += 1
                while i < n and lines[i].startswith("  ") and lines[i].strip() \
                        and not re.match(r"^[-*]\s+", lines[i].strip()):
                    items[-1] += " " + lines[i].strip()
                    i += 1
            out.append("<ul>" + "".join(f"<li>{inline_md(x)}</li>" for x in items) + "</ul>")
            continue

        # --- پاراگراف ---
        if line.strip():
            para = [line.strip()]
            i += 1
            while i < n and lines[i].strip() and \
                    not re.match(r"^(#{1,4}\s|[-*]\s|\d+\.\s|\||>|```|!\[|---)", lines[i].strip()) \
                    and not lines[i].strip().startswith("<"):
                para.append(lines[i].strip())
                i += 1
            out.append("<p>" + inline_md(" ".join(para)) + "</p>")
            continue

        i += 1

    return "\n".join(out)


# ---------------------------------------------------------------------------
CSS = """
:root{
  --ink:#16151d; --ink-2:#3d3a4a; --muted:#6f6d7e;
  --paper:#ffffff; --paper-2:#faf9fc; --line:#e9e5f0;
  --crimson:#a92a30; --blue:#1d5fa8; --teal:#0d7d70; --gold:#a9761a; --plum:#6a3d8f;
  --maxw: 46rem;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{
  margin:0; background:var(--paper); color:var(--ink);
  font-family:'Vazirmatn', -apple-system, 'Segoe UI', Tahoma, sans-serif;
  font-size:17px; line-height:1.95; -webkit-font-smoothing:antialiased;
  text-rendering:optimizeLegibility;
}
.wrap{max-width:var(--maxw); margin:0 auto; padding:0 1.5rem}

/* ---------- جلد ---------- */
.cover{
  background: radial-gradient(1200px 520px at 80% -10%, #241a2e 0%, #14121b 55%, #0d0c12 100%);
  color:#fff; padding:5.5rem 0 4rem; position:relative; overflow:hidden;
}
.cover:after{
  content:""; position:absolute; inset:0;
  background:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='40' height='40'%3E%3Cpath d='M0 40L40 0' stroke='%23ffffff' stroke-opacity='.035'/%3E%3C/svg%3E");
  pointer-events:none;
}
.cover .wrap{position:relative; z-index:1; max-width:52rem}
.kicker{
  font-size:.78rem; letter-spacing:.22em; text-transform:uppercase;
  color:#c9a24a; font-weight:700; margin-bottom:1.4rem;
}
.cover h1{
  font-size:clamp(2.6rem,6vw,4.6rem); line-height:1.12; font-weight:900;
  margin:0 0 1rem; letter-spacing:-.02em;
}
.cover h1 .accent{color:#e0525a}
.cover .sub{
  font-size:clamp(1.05rem,2.2vw,1.35rem); color:#cfc9dd; font-weight:500;
  margin:0 0 2.4rem; line-height:1.75; max-width:40rem;
}
.cover .meta{
  display:flex; flex-wrap:wrap; gap:.6rem 2rem; font-size:.86rem; color:#948ea8;
  border-top:1px solid rgba(255,255,255,.1); padding-top:1.4rem; max-width:40rem;
}
.cover .meta b{color:#e8e4f2; font-weight:600}

/* ---------- نوار پیشرفت ---------- */
#progress{
  position:fixed; top:0; right:0; height:3px; width:0;
  background:linear-gradient(90deg,var(--crimson),var(--gold)); z-index:99;
}

/* ---------- فهرست ---------- */
.toc{
  background:var(--paper-2); border:1px solid var(--line); border-radius:16px;
  padding:1.6rem 1.8rem; margin:2.5rem 0 1rem;
}
.toc h2{font-size:1rem; margin:0 0 .9rem; color:var(--muted); letter-spacing:.06em}
.toc ol{margin:0; padding:0 1.2rem 0 0; columns:2; column-gap:2rem}
.toc li{margin:.35rem 0; font-size:.93rem; break-inside:avoid}
.toc a{color:var(--ink-2); text-decoration:none; border-bottom:1px solid transparent}
.toc a:hover{color:var(--crimson); border-bottom-color:currentColor}
@media(max-width:640px){.toc ol{columns:1}}

/* ---------- محتوا ---------- */
main{padding:2.5rem 0 5rem}
h1{font-size:1.9rem; font-weight:800; margin:3.6rem 0 1.2rem; line-height:1.3}
h1:first-child{margin-top:0}
h2{font-size:1.55rem; font-weight:800; margin:3rem 0 1rem; line-height:1.35;
   padding-top:1.6rem; border-top:1px solid var(--line)}
h2:before{content:""; display:block; width:44px; height:4px; border-radius:2px;
   background:var(--crimson); margin:0 0 .9rem}
h3{font-size:1.18rem; font-weight:700; margin:2.2rem 0 .7rem; color:var(--ink)}
h4{font-size:1.02rem; font-weight:700; margin:1.6rem 0 .5rem; color:var(--ink-2)}
p{margin:0 0 1.15rem; color:var(--ink-2)}
a{color:var(--blue); text-decoration:none; border-bottom:1px solid rgba(29,95,168,.28)}
a:hover{color:var(--crimson); border-bottom-color:rgba(169,42,48,.4)}
strong{font-weight:700; color:var(--ink)}
em{font-style:normal; background:linear-gradient(transparent 62%, #fdf0c9 62%)}
code{
  font-family:ui-monospace,'SF Mono',Menlo,monospace; font-size:.86em;
  background:#f3f0f7; color:#5a3a78; padding:.1em .4em; border-radius:5px;
  direction:ltr; display:inline-block;
}
pre{background:#171520; color:#e6e2f0; padding:1.2rem 1.4rem; border-radius:12px;
    overflow:auto; direction:ltr; text-align:left; font-size:.85rem; line-height:1.6}
pre code{background:none; color:inherit; padding:0}

blockquote{
  margin:1.6rem 0; padding:1rem 1.3rem; border-right:4px solid var(--gold);
  background:linear-gradient(90deg,rgba(169,118,26,.05),rgba(169,118,26,.02));
  border-radius:0 10px 10px 0; color:var(--ink-2); font-size:.98rem;
}
blockquote p:last-child{margin-bottom:0}

ul,ol{margin:0 0 1.2rem; padding-right:1.5rem; color:var(--ink-2)}
li{margin:.35rem 0}
li::marker{color:var(--crimson)}

hr{border:0; height:1px; background:var(--line); margin:2.5rem 0}

/* ---------- جدول ---------- */
.tbl{overflow-x:auto; margin:1.5rem 0 1.9rem; border:1px solid var(--line);
     border-radius:12px; background:#fff}
table{border-collapse:collapse; width:100%; font-size:.92rem; min-width:420px}
thead{background:var(--paper-2)}
th{text-align:right; padding:.8rem .9rem; font-weight:700; color:var(--ink);
   border-bottom:2px solid var(--line); white-space:nowrap}
td{padding:.7rem .9rem; border-bottom:1px solid #f2eff7; color:var(--ink-2);
   vertical-align:top}
tbody tr:last-child td{border-bottom:0}
tbody tr:hover{background:#fcfbfe}
td strong{color:var(--ink)}

/* ---------- نمودار ---------- */
figure{margin:2rem 0; padding:1rem; border:1px solid var(--line); border-radius:16px;
       background:#fff; overflow:hidden}
svg.chart{width:100%; height:auto; display:block}
figcaption{text-align:center; font-size:.85rem; color:var(--muted); margin-top:.7rem}

/* ---------- کادرها ---------- */
.notice{
  border:1px solid #f0d9a8; background:#fffbf0; border-radius:12px;
  padding:1rem 1.2rem; margin:1.6rem 0; font-size:.94rem; color:#6b5320;
}

/* ---------- پاورقی ---------- */
footer{border-top:1px solid var(--line); background:var(--paper-2);
       padding:2.5rem 0 3rem; font-size:.86rem; color:var(--muted)}
footer .wrap{display:flex; justify-content:space-between; gap:1rem; flex-wrap:wrap}

@media(max-width:640px){
  body{font-size:16px; line-height:1.9}
  .cover{padding:3.5rem 0 2.5rem}
  h2{font-size:1.35rem}
  figure{padding:.4rem; margin:1.4rem 0}
  th,td{padding:.6rem .6rem; font-size:.87rem}
}
@media print{
  .cover{background:#fff; color:#111}
  .cover h1,.cover .sub,.cover .meta{color:#111}
  #progress,.toc{display:none}
  h2{page-break-after:avoid}
  figure,table{page-break-inside:avoid}
}
"""

JS = """
const p=document.getElementById('progress');
addEventListener('scroll',()=>{
  const h=document.documentElement;
  const max=h.scrollHeight-h.clientHeight;
  p.style.width=(max>0?(h.scrollTop/max)*100:0)+'%';
});
document.querySelectorAll('.toc a').forEach(a=>{
  a.addEventListener('click',e=>{
    const t=document.querySelector(a.getAttribute('href'));
    if(t){e.preventDefault();t.scrollIntoView({behavior:'smooth',block:'start'});}
  });
});
"""

COVER = """
<div class="cover">
  <div class="wrap">
    <div class="kicker">پژوهش · پروندهٔ کامل</div>
    <h1>مافیا<span class="accent">.</span></h1>
    <p class="sub">
      کالبدشکافی یک بازی: از آزمایشگاه روان‌شناسی مسکو در ۱۹۸۶، تا میزهای کافه‌های تهران،
      تا آزمایشگاه‌های هوش مصنوعی در ۲۰۲۶.
    </p>
    <div class="meta">
      <span><b>پنج لایه</b> · تاریخ، روان‌شناسی، ریاضی، فرهنگ، فناوری</span>
      <span><b>شبیه‌سازی</b> · ۷ آزمایش مونت‌کارلو</span>
      <span><b>منابع</b> · ۲۸ مرجع</span>
    </div>
  </div>
</div>
<div id="progress"></div>
"""


# ---------------------------------------------------------------------------
def main():
    md = open(SRC, encoding="utf-8").read()

    # عنوان را از بدنه برمی‌داریم (در جلد آمده) و تیتر اول را حذف می‌کنیم
    md = re.sub(r"\A#\s+.*?\n", "", md, count=1)

    body = convert(md)

    # فهرست مطالب از h2ها
    toc_items = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', body)
    toc = "".join(f'<li><a href="#{i}">{t}</a></li>' for i, t in toc_items)
    body = body.replace("</h2>", "</h2>", 1)
    # فهرست را بعد از اولین h2 خوب است؛ ساده‌تر: قبل از اولین h2 بگذار
    first_h2 = body.find("<h2 ")
    if first_h2 > 0:
        body = (body[:first_h2]
                + f'<nav class="toc"><h2 style="border:0;padding:0;margin:0 0 .9rem;'
                  f'font-size:1rem">فهرست</h2><ol>{toc}</ol></nav>'
                + body[first_h2:])

    doc = f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>مافیا — پژوهشی جامع</title>
<meta name="description" content="پژوهش جامع دربارهٔ بازی مافیا: تاریخ، روان‌شناسی، ریاضیات، میز ایرانی و شبیه‌سازی مونت‌کارلو.">
<style>
{fonts_css()}
{CSS}
</style>
</head>
<body>
{COVER}
<main><div class="wrap">
{body}
</div></main>
<footer><div class="wrap">
  <span>مافیا — پژوهش جامع · ۲۰۲۶</span>
  <span>کد و دادهٔ شبیه‌سازی: <code>research/mafia_sim.py</code></span>
</div></footer>
<script>{JS}</script>
</body>
</html>"""

    open(OUT, "w", encoding="utf-8").write(doc)
    size = os.path.getsize(OUT) / 1024
    print(f"✓ {OUT}  ({size:.0f} KB)")


if __name__ == "__main__":
    main()
