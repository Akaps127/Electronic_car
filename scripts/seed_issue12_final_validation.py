"""Seed exact, completed rep0 runs into the separate final-validation workspace."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "reports" / "improvement_12" / "followup"
OUT = ROOT / "reports" / "improvement_12" / "final_validation" / "raw"
OUT.mkdir(parents=True, exist_ok=True)

experiments = pd.read_csv(SRC / "issue12_followup_experiments.csv")
keep_exp = (((experiments.scenario == "S0_7yr") & (experiments.variant == "P4") & (experiments.rep == 0))
            | ((experiments.scenario == "S1") & experiments.variant.isin(["P4", "C2-Base"])
               & (experiments.rep == 0)))
exp = experiments.loc[keep_exp].copy()
exp["source_artifact"] = "improvement_12/followup/issue12_followup_experiments.csv"
exp["reused_exact_completed_rep"] = True
exp_path = OUT / "issue12_followup_experiments.csv"
exp.to_csv(exp_path, index=False)

yearly = pd.read_csv(SRC / "issue12_followup_yearly.csv")
keep_year = (((yearly.scenario == "S0_7yr") & (yearly.variant == "P4") & (yearly.rep == 0))
             | ((yearly.scenario == "S1") & yearly.variant.isin(["P4", "C2-Base"])
                & (yearly.rep == 0)))
years = yearly.loc[keep_year].copy()
years["source_artifact"] = "improvement_12/followup/issue12_followup_yearly.csv"
years["reused_exact_completed_rep"] = True
years.to_csv(OUT / "issue12_followup_yearly.csv", index=False)

centers = pd.read_csv(SRC / "issue12_followup_s1.csv")
centers = centers[(centers.rep == 0) & centers.variant.isin(["P4", "C2-Base"])].copy()
centers["source_artifact"] = "improvement_12/followup/issue12_followup_s1.csv"
centers["reused_exact_completed_rep"] = True
centers.to_csv(OUT / "issue12_followup_s1.csv", index=False)

assert set(zip(exp.scenario, exp.variant, exp.rep)) == {
    ("S0_7yr", "P4", 0), ("S1", "P4", 0), ("S1", "C2-Base", 0)
}
assert len(years) == 21
assert len(centers) == 10
print(f"seeded completed runs: experiments={len(exp)}, yearly={len(years)}, S1 centers={len(centers)}")
