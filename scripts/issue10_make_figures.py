"""Render the compact Issue 10 diagnostic figure from generated CSV tables."""
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"reports"/"issue10"


def main():
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9,
        "axes.spines.top":False,"axes.spines.right":False})
    fig, axes=plt.subplots(1,3,figsize=(15,5),constrained_layout=True)

    terms=pd.read_csv(OUT/"paired_accounting_terms.csv")
    terms=terms[~terms.term.isin(["equip_cost","ledger_residual","outside_cost","outside_realized_value"])].copy()
    labels={"sale_value":"Sale value","first_tier_cost":"Tier 1 cost",
        "full_test_cost":"Pack test (F) cost","module_test_cost":"Module test (M) cost",
        "holding_cost":"Holding cost","transport_cost":"Transport cost",
        "terminal_inventory_value":"Terminal inventory"}
    terms["label"]=terms.term.map(labels).fillna(terms.term)
    terms=terms.sort_values("net_contribution_per_day")
    colors=["#bd4b4b" if v<0 else "#2f855a" for v in terms.net_contribution_per_day]
    ax=axes[0]
    ax.barh(terms.label,terms.net_contribution_per_day,color=colors)
    ax.axvline(0,color="#333333",lw=.8)
    ax.set_title("Unlimited storage: profit bridge")
    ax.set_xlabel("R2 − R0 contribution (USD/day)")

    ax=axes[1]
    s0=pd.read_csv(OUT/"paired.csv").iloc[0]
    finite=pd.read_csv(OUT/"finite_storage_paired.csv").query("metric == 'net_terminal_after_equip'").iloc[0]
    means=[s0.R2_minus_R0, -finite.R0_minus_R2]
    lows=[s0.ci95_low, -finite.ci95_high]
    highs=[s0.ci95_high, -finite.ci95_low]
    y=[1,0]
    ax.errorbar(means,y,xerr=[[m-l for m,l in zip(means,lows)],[h-m for h,m in zip(highs,means)]],
        fmt="o",color="#2b6cb0",capsize=4)
    ax.axvline(0,color="#333333",lw=.8)
    ax.set_yticks(y,["S0 unlimited","S1 current capacity"])
    ax.set_title("Paired net effect of R2")
    ax.set_xlabel("R2 − R0 (USD/day), 95% CI")

    ax=axes[2]
    centers=pd.read_csv(OUT/"operating_centers_s0.csv").pivot(index="center",columns="routing",values="avg_packs_per_year").fillna(0)
    centers["delta"]=centers.R2-centers.R0
    centers=centers.sort_values("delta")
    colors=["#bd4b4b" if v<0 else "#2f855a" for v in centers.delta]
    ax.barh(centers.index,centers.delta,color=colors)
    ax.axvline(0,color="#333333",lw=.8)
    ax.set_title("Unlimited storage: center flow shift")
    ax.set_xlabel("R2 − R0 (packs/year)")

    fig.suptitle("C1 + P4 routing diagnosis",fontsize=14,fontweight="bold")
    fig.savefig(OUT/"issue10_diagnostics.png",dpi=180,bbox_inches="tight")
    fig.savefig(OUT/"issue10_diagnostics.svg",bbox_inches="tight")


if __name__=="__main__": main()
