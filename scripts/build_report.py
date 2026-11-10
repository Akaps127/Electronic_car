"""docs/report/*.md -> reports/site/report.html (one styled, self-contained page).

Run from repo root:  uv run python scripts/build_report.py
Markdown is the only source; HTML is generated, never edited by hand.
Mermaid diagrams (```mermaid blocks) render in the browser via a pinned CDN script.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "report"
OUT = ROOT / "reports" / "site" / "report.html"
ORDER = ["00_summary", "01_current_state", "02_problem", "03_our_approach",
         "04_methods", "05_results", "06_conclusion", "appendix"]

CSS = """
:root{--surface:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--line:#e4e3df;--accent:#2a78d6;--soft:#f3f2ee;
--rm:#2a78d6;--ru:#1baf7a;--rc:#eb6834}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--surface:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;
--line:#383835;--accent:#3987e5;--soft:#242422}}
*{box-sizing:border-box}
body{margin:0;background:var(--surface);color:var(--ink);font:16px/1.75 "Pretendard","Malgun Gothic","Apple SD Gothic Neo",sans-serif}
.wrap{display:grid;grid-template-columns:260px minmax(0,1fr);max-width:1180px;margin:0 auto;gap:40px;padding:32px 16px}
nav{position:sticky;top:24px;align-self:start;font-size:14px;max-height:calc(100vh - 48px);overflow:auto}
nav a{color:var(--ink2);text-decoration:none;display:block;padding:3px 0}
nav a:hover{color:var(--accent)}
nav .toc ul{list-style:none;padding-left:12px;margin:0}
nav .toc>ul{padding-left:0}
main{min-width:0}
header.cover{border-bottom:1px solid var(--line);padding-bottom:20px;margin-bottom:28px}
header.cover h1{font-size:30px;line-height:1.3;margin:0 0 8px}
header.cover p{color:var(--ink2);margin:0}
h1{font-size:26px;margin:56px 0 12px;padding-top:12px;border-top:3px solid var(--accent)}
h2{font-size:20px;margin:36px 0 10px}
h3{font-size:17px;margin:28px 0 8px}
p,li{max-width:76ch}
a{color:var(--accent)}
table{border-collapse:collapse;width:100%;margin:14px 0;font-size:14px;display:block;overflow-x:auto}
th,td{border-bottom:1px solid var(--line);padding:8px 10px;text-align:left;vertical-align:top}
th{background:var(--soft);font-weight:600;white-space:nowrap}
td{font-variant-numeric:tabular-nums}
td:first-child{min-width:5.5em}
code{background:var(--soft);padding:1px 5px;border-radius:4px;font-size:.9em}
pre{background:var(--soft);padding:14px;border-radius:8px;overflow-x:auto;line-height:1.5}
pre code{background:none;padding:0}
blockquote{margin:16px 0;padding:10px 16px;border-left:4px solid var(--accent);background:var(--soft);border-radius:0 8px 8px 0}
img{max-width:100%;height:auto;border-radius:6px;display:block;margin:14px 0;border:1px solid var(--line)}
.mermaid{background:var(--soft);border-radius:8px;padding:12px;margin:16px 0;text-align:center}
footer{color:var(--ink2);font-size:13px;margin-top:64px;border-top:1px solid var(--line);padding-top:12px}
@media (max-width:860px){.wrap{grid-template-columns:1fr}nav{position:static;max-height:none}}
"""

MERMAID = ('<script type="module">import mermaid from '
           '"https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.esm.min.mjs";'
           'mermaid.initialize({startOnLoad:true,theme:"neutral",fontFamily:"Malgun Gothic"});</script>')


def _mermaid_blocks(md_text: str) -> str:
    # ```mermaid ... ``` -> <div class="mermaid">...</div> before markdown conversion
    return re.sub(r"```mermaid\n(.*?)```", lambda m: f'<div class="mermaid">\n{m.group(1)}</div>',
                  md_text, flags=re.S)


def build() -> Path:
    parts = []
    for stem in ORDER:
        f = SRC / f"{stem}.md"
        if f.exists():
            parts.append(_mermaid_blocks(f.read_text(encoding="utf-8")).replace("../../reports/figures/", "../figures/"))
    md = markdown.Markdown(extensions=["tables", "fenced_code", "toc", "sane_lists", "md_in_html"],
                           extension_configs={"toc": {"toc_depth": "1-2"}})
    body = md.convert("\n\n".join(parts))
    stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    html = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>사용후 배터리 판정 시스템 보고서</title><style>{CSS}</style></head><body>
<div class="wrap"><nav><strong>목차</strong><div class="toc">{md.toc}</div></nav><main>
<header class="cover"><h1 style="border:0;margin:0;padding:0">사용후 전기차 배터리 검사·분해·경로 판정 시스템</h1>
<p>동국대 산업시스템공학 종합설계 2026-2 · 살아 있는 보고서 · 생성 {stamp}</p></header>
{body}
<footer>원본: docs/report/*.md · 이 파일은 scripts/build_report.py가 만든다 (손으로 고치지 않음)</footer>
</main></div>{MERMAID}</body></html>"""
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    return OUT


if __name__ == "__main__":
    print("saved", build())
