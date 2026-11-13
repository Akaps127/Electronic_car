"""M10 network data: national demand scenarios, province split, centers, road distances, transport cost.

Decisions #40-#43, #47 (Phase 2). Every number is registered in data/params/parameters.csv.
  demand  : national retirements (public + private). 2025 = 8,321 (F30). 2030 = 80,000 / 107,500 / 170,000
            (low / base / high). Log-linear in between. 2031-2033 borrow the KECO public growth 2030 -> 2033 (F52).
  split   : province share = share of EV registrations (MOLIT, end of 2025), decision #41 (assumption).
  distance: great-circle km x road detour factor 1.3 (Jeon et al. 2017: Korean si-gun-gu average 1.36).
  cost    : KRW per pack-km = truck KRW/km / packs per truck (957-2,277 KRW/km safe-freight rates, 17 packs per 11 t truck).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from battery_triage.m3_inflow.inflow import PUBLIC_KNOWN

ROOT = Path(__file__).resolve().parents[3]
NET = ROOT / "data" / "external" / "network"
SIDO = ["서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기", "강원",
        "충북", "충남", "전북", "전남", "경북", "경남", "제주"]

NATIONAL_2025 = 8321                                          # F30
NATIONAL_2030 = {"low": 80000, "base": 107500, "high": 170000}  # smarttoday 2021 / F30 / MOLIT 2026.10
DETOUR = 1.3
TRUCK_KRW_PER_KM = {"low": 957.0, "base": 1617.0, "high": 2277.0}   # safe-freight rates 2020 (cement / mid / container)
PACKS_PER_TRUCK = 17                                          # 11 t truck with a multi-model battery container
FX = 1422.0


def national_demand(year: int, case: str = "base") -> float:
    """Packs retired nationally in a calendar year."""
    a, b = NATIONAL_2025, NATIONAL_2030[case]
    if year <= 2025:
        return float(a)
    if year <= 2030:
        return float(a * (b / a) ** ((year - 2025) / 5))
    if year > max(PUBLIC_KNOWN):
        raise ValueError(f"no growth path beyond {max(PUBLIC_KNOWN)}")
    return float(b * PUBLIC_KNOWN[year] / PUBLIC_KNOWN[2030])


def sido_share(asof: str = "2025-12") -> pd.Series:
    """Share of EV registrations by province (all vehicle types), decision #41."""
    df = pd.read_csv(ROOT / "data" / "external" / "molit" / "ev_registrations_by_sido.csv", encoding="utf-8-sig")
    row = df[(df["기준"] == asof) & (df["구분"] == "전기_전체차종")].iloc[0]
    s = pd.Series({k: float(row[k]) for k in SIDO})
    return s / s.sum()


def sido_demand(year: int, case: str = "base", asof: str = "2025-12") -> pd.Series:
    return national_demand(year, case) * sido_share(asof)


def centers() -> pd.DataFrame:
    return pd.read_csv(NET / "centers.csv", encoding="utf-8")


def sido_points() -> pd.DataFrame:
    return pd.read_csv(NET / "sido_centroids.csv", encoding="utf-8").set_index("sido").loc[SIDO]


def haversine_km(lat1, lon1, lat2, lon2) -> np.ndarray:
    r = 6371.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp, dl = p2 - p1, np.radians(np.asarray(lon2) - np.asarray(lon1))
    h = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * r * np.arcsin(np.sqrt(h))


def distance_matrix(detour: float = DETOUR) -> pd.DataFrame:
    """Road km from each province point (rows) to each center (columns)."""
    s, c = sido_points(), centers()
    d = haversine_km(s.lat.to_numpy()[:, None], s.lon.to_numpy()[:, None],
                     c.lat.to_numpy()[None, :], c.lon.to_numpy()[None, :]) * detour
    return pd.DataFrame(d, index=s.index, columns=c.center_id)


def transport_usd_per_pack_km(case: str = "base") -> float:
    return TRUCK_KRW_PER_KM[case] / PACKS_PER_TRUCK / FX


# ---------------------------------------------------------------- tier-1 information (decision #43, work order "가정의 근거")
DOMESTIC_SHARE = {2022: 0.75, 2023: 0.708, 2024: 0.64, 2025: 0.572}   # 1 - imported EV share of sales (fnnews 2026.1.20)
BMS_LAG = 5                       # a pack retired in year y was sold around y - 5 (assumption, decision #50)
MANDATE_SALES_FROM = 2027         # diagnostic data free of charge for cars sold after the 2026.8 rule (ddaily 2026.8.19)


def bms_share_path(year: int, case: str = "mid") -> float:
    """Share of retired packs whose BMS data the evaluator can read.
    low : 41.4 % kept (KECO today, 12 of 29 models, F12)
    mid : domestic share of the sales year (only domestic makers provide data); sales years outside 2022-2025 clamp
    high: as mid, but packs sold from 2027 on (after the data mandate) are all readable"""
    if case == "low":
        return 0.414
    sy = year - BMS_LAG
    if case == "high" and sy >= MANDATE_SALES_FROM:
        return 1.0
    sy = min(max(sy, min(DOMESTIC_SHARE)), max(DOMESTIC_SHARE))
    return DOMESTIC_SHARE[sy]


DIRECT_RECYCLE = 0.32             # history says recycle (accident, flood, damage): skips the center (0.20-0.44)


# ---------------------------------------------------------------- center equipment (decisions #42, #44, #50)
WORKDAYS_PER_MONTH = 261 / 12     # weekdays
FAIL_FACTOR = 3.45 / 3.97         # throughput with 5 % test failures / without (V&V-1, R-602)
WORKER_USD_YEAR = 25830 / FX * 2080     # one disassembly worker (F50 wage, 40 h x 52 weeks)
CHAMBER_USD_YEAR = 42536.0        # EQUIP_COST_CHAMBER (F66 / 5 years)
RACK_USD_YEAR = 42536.0           # module rack: same price as a pack chamber (assumption, DOE 0.5-1.0x)
BENCH_PACKS_PER_DAY = 6           # 480 min / 75.3 min (decision #49)


def center_table(keco_other_F: int = 0) -> pd.DataFrame:
    """Existing equipment and operating mode per center.
    keco : staff 09-18 on weekdays -> two test windows per weekday (09, 17), decision #39
    auto : Pohang automated line, windows at 09 and 21 every day; 150 packs/day / 2 per channel-day = 75 channels
    Pack channels in use: Seoul metro 2 (F10). The other three KECO centers: 0 in use (G6 V&V-B, decision #51:
    stock and supply both say only the metro center tests); keco_other_F=2 = procurement record (sensitivity)."""
    c = centers().set_index("center_id")
    c["mode"] = np.where(c.kind == "pohang", "auto", "keco")
    c["F0"] = np.where(c.kind == "pohang", 75, np.where(c.index == "KECO_SH", 2, keco_other_F))
    c["R0"] = 0                                        # no module rack confirmed anywhere
    c["B0"] = 0
    c["storage"] = np.where(c.kind == "pohang", 3000, 1253)   # national 5,011 / 4 (F53); Pohang 20 days at 150/day
    return c


def monthly_capacity(mode: str) -> dict:
    """Tests per unit per month. Pack channel: one test per window. Module rack: one pack after a day-window
    bench, so one per weekday. Bench: one worker opens 6 packs per weekday.
    Pohang channels come from 150/day back-computed with OEE 0.667, so their losses are already inside (no FAIL_FACTOR)."""
    f = 2 * 365 / 12 if mode == "auto" else 2 * WORKDAYS_PER_MONTH * FAIL_FACTOR
    return {"F": f, "R": WORKDAYS_PER_MONTH * FAIL_FACTOR, "B": BENCH_PACKS_PER_DAY * WORKDAYS_PER_MONTH}


def transport_usd(case: str = "base", detour: float = DETOUR) -> pd.DataFrame:
    """USD per pack from each province (rows) to each center (columns)."""
    return distance_matrix(detour) * transport_usd_per_pack_km(case)
