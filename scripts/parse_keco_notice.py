"""Parse a re.or.kr EV-battery sale notice (HWP) into CSV rows (data/external/keco_auction/).

Reuse notices   -> notice_<id>.csv           one row per pack (id, model, reg date, kWh, SOH %, test method, price)
Recycling notices -> notice_<id>_recycle.csv  one row per lot (model, Ah, kWh, qty, site, reason); no SOH exists there

HWP files are untrusted downloads: run this script with the project venv and `-I`, on a copy kept outside the repo:
  uv run python -I scripts/parse_keco_notice.py <file.hwp> --notice-id 20261104033 --kind reuse
"""
from __future__ import annotations

import argparse
import re
import struct
import zlib
from pathlib import Path

import olefile
import pandas as pd

OUT = Path("data/external/keco_auction")
REGION_ID = re.compile(r"^(수도권|충청권|영남권|호남권|강원권|제주권)-(\d+)$")


def hwp_lines(path: str) -> list[str]:
    """Paragraph texts of an HWP5 file (PARA_TEXT records only)."""
    ole = olefile.OleFileIO(path)
    hdr = ole.openstream("FileHeader").read()
    compressed = struct.unpack("<I", hdr[36:40])[0] & 1
    secs = sorted([e for e in ole.listdir() if e[0] == "BodyText"], key=lambda e: int(e[1][7:]))
    out: list[str] = []
    for e in secs:
        data = ole.openstream(e).read()
        data = zlib.decompress(data, -15) if compressed else data
        i = 0
        while i < len(data):
            h = struct.unpack("<I", data[i:i + 4])[0]; i += 4
            tag, size = h & 0x3FF, (h >> 20) & 0xFFF
            if size == 0xFFF:
                size = struct.unpack("<I", data[i:i + 4])[0]; i += 4
            rec = data[i:i + size]; i += size
            if tag != 67:
                continue
            txt, j = [], 0
            while j + 1 < len(rec):
                c = struct.unpack("<H", rec[j:j + 2])[0]
                if c in (10, 13):
                    txt.append("\n"); j += 2
                elif c == 0 or 24 <= c <= 31:
                    j += 2
                elif c < 32:
                    j += 16
                else:
                    txt.append(chr(c)); j += 2
            out.append("".join(txt).strip())
    return [l for l in out if l]


def parse_reuse(lines: list[str], notice_id: str, source: str) -> pd.DataFrame:
    rows, seen = [], set()
    for k, l in enumerate(lines):
        m = REGION_ID.match(l)
        if not m or l in seen or k + 7 >= len(lines):
            continue
        model, reg, kwh, soh, method, qty, price = lines[k + 1:k + 8]
        try:
            row = dict(notice_id=notice_id, manage_id=l, model=model, reg_yymm=reg, kwh=float(kwh), soh_pct=float(soh),
                       test_method=method, qty=int(qty), reserve_price_krw=int(price.replace(",", "")),
                       region=m.group(1), stream="재사용 매각", source=source)
        except ValueError:
            raise SystemExit(f"unexpected cell layout after {l}: {lines[k + 1:k + 8]}")
        seen.add(l); rows.append(row)
    return pd.DataFrame(rows)


def parse_recycle(lines: list[str], notice_id: str, source: str) -> pd.DataFrame:
    # keep only the first lot table (the HWP repeats it in an annex)
    end = next((i for i, l in enumerate(lines) if l.startswith("2. ")), len(lines))
    L = lines[:end]
    rows = []
    # Gyeongbuk TP format: "<model> 폐배터리 팩", "(50Ah, 16kWh)", "12개"
    for i, l in enumerate(L):
        m = re.match(r"^(.+?) 폐배터리 팩$", l)
        if m and i + 2 < len(L):
            sp = re.match(r"^\((\d+)Ah, ([\d.]+)kWh\)$", L[i + 1])
            q = re.match(r"^(\d+)개$", L[i + 2])
            if sp and q:
                rows.append(dict(model=m.group(1), ah=int(sp.group(1)), kwh=float(sp.group(2)), qty=int(q.group(1)),
                                 site="(재)경북테크노파크 이차전지종합관리센터", reason=L[i + 3] if i + 3 < len(L) else ""))
    if rows:
        return pd.DataFrame(rows).assign(notice_id=notice_id, source=source)
    # KECO format: model line(s), "(180Ah, 64kWh,", "재활용 용도)", qty, 한국환경공단, <region> 거점수거센터, remark...
    i = 0
    while i < len(L):
        if not re.match(r"^\(\d+Ah, [\d.]+kWh,$", L[i]):
            i += 1; continue
        ah, kwh = re.match(r"^\((\d+)Ah, ([\d.]+)kWh,$", L[i]).groups()
        name_parts = []
        j = i - 1
        while j >= 0 and "폐배터리 팩" in L[j] or (j >= 0 and re.search(r"EV$", L[j])):
            name_parts.insert(0, L[j]); j -= 1
        model = re.sub(r"\s*폐배터리 팩(\(\d\))?", "", " ".join(name_parts)).replace("전기자동차", "").strip()
        k = i + 2                                           # after "재활용 용도)"
        lot_reason = ""
        while k < len(L) and re.match(r"^\d+$", L[k]) and k + 2 < len(L) and L[k + 1] == "한국환경공단":
            qty, region = int(L[k]), L[k + 2].replace(" 거점수거센터", "")
            rem = []
            k += 3
            while k < len(L) and not re.match(r"^\d+$", L[k]) and not re.match(r"^\(\d+Ah", L[k]) \
                    and "폐배터리 팩" not in L[k] and not re.search(r"EV$", L[k]) and not L[k].startswith("2. ") \
                    and not L[k].startswith("※") and len(L[k]) <= 40:
                rem.append(L[k]); k += 1
            reason = " ".join(rem) or lot_reason            # extra sites of one lot share its remark
            lot_reason = lot_reason or reason
            rows.append(dict(model=model, ah=int(ah), kwh=float(kwh), qty=qty, site=f"한국환경공단 {region}",
                             reason=reason))
        i = max(k, i + 1)
    return pd.DataFrame(rows).assign(notice_id=notice_id, source=source)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("hwp")
    ap.add_argument("--notice-id", required=True)
    ap.add_argument("--kind", choices=["reuse", "recycle"], required=True)
    ap.add_argument("--source", default="")
    a = ap.parse_args()
    src = a.source or f"re.or.kr 공고 {a.notice_id} 첨부 HWP"
    lines = hwp_lines(a.hwp)
    df = (parse_reuse if a.kind == "reuse" else parse_recycle)(lines, a.notice_id, src)
    name = f"notice_{a.notice_id}" + ("" if a.kind == "reuse" else "_recycle") + ".csv"
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / name, index=False, encoding="utf-8")
    print(name, len(df), "rows")
    print(df.drop(columns=["source"]).head(40).to_string(index=False))
