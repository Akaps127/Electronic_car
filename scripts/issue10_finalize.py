"""Build paired term and finite-storage tables from Issue 10 outputs."""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue10"


def ci(x):
    x = pd.to_numeric(pd.Series(x), errors="coerce").dropna().to_numpy(float)
    mean = float(x.mean())
    half = float(stats.t.ppf(.975, len(x)-1) * stats.sem(x)) if len(x) > 1 else np.nan
    return mean, mean-half, mean+half, len(x)


def main():
    terms = pd.read_csv(OUT / "accounting_terms.csv")
    paired_terms = []
    costs = {"first_tier_cost", "full_test_cost", "module_test_cost", "outside_cost",
             "holding_cost", "transport_cost", "equip_cost"}
    positive = {"sale_value", "outside_realized_value", "terminal_inventory_value"}
    s0 = terms[terms.scenario == "S0_unlimited"]
    for term, g in s0.groupby("term"):
        p = g.pivot(index="rep", columns="routing", values="amount_per_day")
        raw = p["R2"] - p["R0"]
        sign = -1 if term in costs else (1 if term in positive else 1)
        m, lo, hi, n = ci(raw)
        cm, clo, chi, _ = ci(raw * sign)
        paired_terms.append({"term": term, "R2_minus_R0_amount_per_day": m,
            "ci95_low": lo, "ci95_high": hi, "net_contribution_per_day": cm,
            "net_contribution_ci95_low": clo, "net_contribution_ci95_high": chi,
            "share_of_mean_net_loss_pct": np.nan, "paired_reps": n})
    pt = pd.DataFrame(paired_terms)
    net_loss = float(pt.loc[pt.term == "ledger_residual", "net_contribution_per_day"].iloc[0]) if (pt.term == "ledger_residual").any() else np.nan
    # The observed total difference includes terminal inventory and equipment; use the direct paired result.
    reps = pd.read_csv(OUT / "replications.csv")
    s0rep = reps[reps.scenario == "S0_unlimited"].pivot(index="rep", columns="routing", values="net_terminal_after_equip")
    dnet = s0rep.R2 - s0rep.R0
    observed = float(dnet.mean())
    if observed:
        pt["share_of_mean_net_loss_pct"] = pt["net_contribution_per_day"] / observed * 100
    pt.to_csv(OUT / "paired_accounting_terms.csv", index=False)

    # S1 R2 comes from the already completed, exactly matched Issue 06 arm.
    new = reps[(reps.scenario == "S1_current") & (reps.routing == "R0")].set_index("rep")
    r0terms = terms[(terms.scenario == "S1_current") & (terms.routing == "R0")]
    outside = r0terms[r0terms.term == "outside_cost"].set_index("rep")["amount_total"]
    new["outsourced_cost"] = outside
    rejected = pd.read_csv(OUT / "refused_center_year.csv")
    rejected = rejected[(rejected.scenario == "S1_current") & (rejected.routing == "R0")]
    new["outsourced_transport"] = rejected.groupby("rep")["transport_cost"].sum()
    old = pd.read_csv(ROOT / "reports" / "issue06_storage" / "replications.csv")
    old = old[(old.scenario == "S1_current") & (old.policy_label == "P4_R2")].set_index("rep")
    pairs = []
    mapping = {"net_terminal_after_equip": "net_terminal_after_equip",
        "days_to_label": "days_to_label", "refused": "refused",
        "unlabelled_end": "unlabelled_end", "outsourced_cost": "outsourced_cost",
        "outsourced_transport": "outsourced_transport"}
    for metric, col in mapping.items():
        d = new[col].sort_index() - old[col].sort_index()
        m, lo, hi, n = ci(d)
        pairs.append({"metric": metric, "R0_minus_R2": m, "ci95_low": lo, "ci95_high": hi,
                      "R0_greater_reps": int((d > 0).sum()), "paired_reps": n})
    pd.DataFrame(pairs).to_csv(OUT / "finite_storage_paired.csv", index=False)

    # Center/year volume and disposition crosswalk: our R0 plus Issue 06 R2.
    flows = pd.read_csv(OUT / "routed_flows.csv")
    r0raw = flows[(flows.scenario == "S1_current") & (flows.routing == "R0")]
    r0 = r0raw.groupby(["rep", "year", "center"], as_index=False).routed.sum().groupby(
        ["year", "center"], as_index=False).routed.mean()
    lab = pd.read_csv(OUT / "labelled_center_year.csv")
    lab = lab[(lab.scenario == "S1_current") & (lab.routing == "R0")]
    lab = lab.groupby(["rep", "year_label", "center", "how"], as_index=False).packs.sum().groupby(
        ["year_label", "center", "how"], as_index=False).packs.mean()
    r0wide = lab.pivot(index=["year_label", "center"], columns="how", values="packs").fillna(0).reset_index()
    r0wide = r0wide.rename(columns={"year_label": "year"})
    centers = pd.read_csv(ROOT / "reports" / "issue06_storage" / "center_yearly.csv")
    r2 = centers[(centers.scenario == "S1_current") & (centers.policy_label == "P4_R2")].groupby(["year", "center"], as_index=False).agg(
        arrivals=("arrivals", "mean"), labelled=("labelled", "mean"), refused=("outsourced", "mean"),
        occupancy_share=("occupancy_mean_share", "mean"), days_at_capacity=("days_at_capacity", "mean"))
    r0stats = r0.merge(r0wide, on=["year", "center"], how="left").rename(columns={"routed": "arrivals"})
    r0ref = pd.read_csv(OUT / "refused_center_year.csv")
    r0ref = r0ref.groupby(["rep", "year", "center"], as_index=False)["refused"].sum().groupby(
        ["year", "center"], as_index=False)["refused"].mean()
    r0stats = r0stats.merge(r0ref, on=["year", "center"], how="left").fillna({"refused": 0})
    r0stats["routing"] = "R0"
    r2["routing"] = "R2"
    pd.concat([r0stats, r2], ignore_index=True, sort=False).to_csv(OUT / "finite_center_yearly.csv", index=False)


if __name__ == "__main__":
    main()
