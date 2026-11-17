from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "final_integration"
DECKS = [
    Path(r"D:\종설 최종_전기차\사용후_전기차_배터리_연구전체설명_보완전.pptx"),
    Path(r"D:\종설 최종_전기차\사용후_전기차_배터리_연구전체설명.pptx"),
    Path(r"D:\종설 최종_전기차\배터리_연구_보완검증_현황_20261115.pptx"),
]
NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}


def main() -> None:
    rows = []
    for deck in DECKS:
        if not deck.exists():
            continue
        with zipfile.ZipFile(deck) as z:
            slides = [n for n in z.namelist()
                      if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
            slides.sort(key=lambda n: int(re.search(r"slide(\d+)", n).group(1)))
            for path in slides:
                root = ET.fromstring(z.read(path))
                slide_no = int(re.search(r"slide(\d+)", path).group(1))
                for sp in root.findall(".//{http://schemas.openxmlformats.org/presentationml/2006/main}sp"):
                    texts = [node.text or "" for node in sp.findall(".//a:t", NS)]
                    text = "".join(texts).strip()
                    if text:
                        rows.append({"deck": str(deck), "slide": slide_no, "text": text})
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(OUT / "presentation_text_inventory.csv", index=False)
    print(pd.DataFrame(rows).groupby("deck").slide.nunique().to_string())


if __name__ == "__main__":
    main()
