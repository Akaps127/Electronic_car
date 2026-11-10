"""M1: PulseBat processed-feature workbooks -> one tidy table (battery x measured SOC).

Spec: docs/01_module_spec.md M1. Decisions: #11 (processed features only), #25 (field_retired flag).
"""
from pathlib import Path

import pandas as pd

U_COLS = [f"U{i}" for i in range(1, 22)]

# Upstream README table (Batch, usage history). NMC 2.1Ah = lab accelerated aging -> not field retired.
DATASET_INFO = {
    "NMC_2.1Ah": {"batch": 1, "usage": "Lab", "fmt": "Cylinder", "field_retired": False},
    "LMO_10Ah": {"batch": 1, "usage": "HEV1", "fmt": "Pouch", "field_retired": True},
    "NMC_21Ah": {"batch": 1, "usage": "BEV1", "fmt": "Pouch", "field_retired": True},
    "LFP_35Ah": {"batch": 1, "usage": "HEV2", "fmt": "Prismatic", "field_retired": True},
    "LMO_25Ah": {"batch": 2, "usage": "PHEV1", "fmt": "Pouch", "field_retired": True},
    "LMO_26Ah": {"batch": 2, "usage": "HEV3", "fmt": "Pouch", "field_retired": True},
}


def _group_id(dataset: str, ids: pd.Series) -> pd.Series:
    # NMC 2.1Ah: 'D3-100' = physical cell D3 at one ageing point -> group by physical cell (no leakage)
    if dataset.startswith("NMC_2.1Ah"):
        return ids.astype(str).str.split("-").str[0]
    return ids.astype(str)


def load_processed(processed_dir: str | Path) -> pd.DataFrame:
    frames = []
    for f in sorted(Path(processed_dir).glob("*_W_5000.xlsx")):
        dataset = f.name.replace("_W_5000.xlsx", "")
        d = pd.read_excel(f, sheet_name="SOC ALL")
        d = d.rename(columns={"SOE": "SOCR"})
        d["dataset"] = dataset
        d["group_id"] = dataset + ":" + _group_id(dataset, d["ID"])
        d["battery_id"] = dataset + ":" + d["ID"].astype(str)
        info = DATASET_INFO[dataset]
        for k, v in info.items():
            d[k] = v
        frames.append(d[["dataset", "battery_id", "group_id", "Mat", "Qn", "Q", "SOH", "SOC",
                         "batch", "usage", "fmt", "field_retired"] + U_COLS])
    out = pd.concat(frames, ignore_index=True)
    out["SOC"] = out["SOC"].astype(int)
    return out


def build_features(processed_dir: str | Path = "data/raw/pulsebat_processed",
                   out_path: str | Path = "data/derived/features.parquet") -> pd.DataFrame:
    df = load_processed(processed_dir)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_path, index=False)
    return df


if __name__ == "__main__":
    df = build_features()
    print(df.groupby("dataset").agg(batteries=("battery_id", "nunique"), groups=("group_id", "nunique"),
                                    rows=("SOH", "size"), soh_min=("SOH", "min"), soh_max=("SOH", "max")))
