"""Zenodo 13360631(14.4GB)에서 '가공 특징 엑셀'만 골라 받는다 (전체 zip을 받지 않음).

HTTP Range 요청으로 zip의 목차와 필요한 파일 조각만 읽는다. 받는 양: 파일당 약 0.3MB.
실행 (저장소 루트에서):  uv run python scripts/fetch_zenodo_processed.py
결과: data/raw/pulsebat_processed/LMO_25Ah_W_5000.xlsx, LMO_26Ah_W_5000.xlsx
데이터 라이선스: CC BY 4.0 (Zenodo 레코드 표기, 2026-11-08 확인)
"""
import io, sys, zipfile, urllib.request
from pathlib import Path

URL = "https://zenodo.org/records/13360631/files/Batch%202-Model%20Validation.zip?download=1"
WANT = ["ProcessedData_adjustable/25Ah LMO/LMO_25Ah_W_5000.xlsx",
        "ProcessedData_adjustable/26Ah LMO/LMO_26Ah_W_5000.xlsx"]


class RangeFile(io.RawIOBase):
    """읽을 때마다 필요한 바이트만 가져오는 읽기 전용 파일 객체."""
    def __init__(self, fetch, size):
        self.fetch, self.size, self.pos = fetch, size, 0
    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.pos
    def seek(self, off, whence=0):
        self.pos = {0: off, 1: self.pos + off, 2: self.size + off}[whence]
        return self.pos
    def read(self, n=-1):
        if n is None or n < 0: n = self.size - self.pos
        n = min(n, self.size - self.pos)
        if n <= 0: return b""
        data = self.fetch(self.pos, self.pos + n - 1)
        self.pos += len(data)
        return data
    def readinto(self, b):
        d = self.read(len(b)); b[:len(d)] = d; return len(d)


def http_fetch(url):
    def f(a, b):
        req = urllib.request.Request(url, headers={"Range": f"bytes={a}-{b}", "User-Agent": "battery-triage"})
        with urllib.request.urlopen(req, timeout=120) as r:
            if r.status != 206: raise RuntimeError(f"Range 미지원 응답: {r.status}")
            return r.read()
    return f


def http_size(url):
    req = urllib.request.Request(url, headers={"Range": "bytes=0-0", "User-Agent": "battery-triage"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return int(r.headers["Content-Range"].split("/")[1])


def extract(rf, want, out_dir):
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BufferedReader(rf, buffer_size=1 << 20)) as z:
        for name in want:
            p = out_dir / Path(name).name
            p.write_bytes(z.read(name))
            print("saved", p, p.stat().st_size, "bytes")


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "data/raw/pulsebat_processed"
    size = http_size(URL)
    print("zip size", size)
    extract(RangeFile(http_fetch(URL), size), WANT, out)
