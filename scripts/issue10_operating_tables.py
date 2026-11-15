"""Create compact center, path and SIDO operating tables for the Issue 10 report."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue10"


def main():
    years = 7
    flows = pd.read_csv(OUT / "routed_flows.csv")
    s0 = flows[flows.scenario == "S0_unlimited"]
    s0.groupby(["routing", "center"], as_index=False).routed.sum().assign(
        avg_packs_per_year=lambda d: d.routed / 30 / years).to_csv(OUT / "operating_centers_s0.csv", index=False)
    s0.groupby(["routing", "sido", "center"], as_index=False).routed.sum().assign(
        avg_packs_per_year=lambda d: d.routed / 30 / years).to_csv(OUT / "sido_center_flows_s0.csv", index=False)

    labels = pd.read_csv(OUT / "labelled_center_year.csv")
    labels[labels.scenario == "S0_unlimited"].groupby(["routing", "how"], as_index=False).agg(
        packs=("packs", "sum"), sale_value=("sale_value", "sum"),
        first_tier_cost=("first_tier_cost", "sum"), full_test_cost=("full_test_cost", "sum"),
        module_test_cost=("module_test_cost", "sum"), total_test_cost=("total_test_cost", "sum"),
        transport_cost=("transport_cost", "sum"),
        days_to_label=("days_to_label", "mean")).assign(
        avg_packs_per_year=lambda d: d.packs / 30 / years,
        avg_sale_value_per_day=lambda d: d.sale_value / 30 / 2557).to_csv(OUT / "operating_paths_s0.csv", index=False)

    centers = pd.read_csv(OUT / "finite_center_yearly.csv")
    centers["labelled"] = centers["labelled"].fillna(centers[["F", "M", "now"]].sum(axis=1))
    centers.groupby(["routing", "center"], as_index=False).agg(
        arrivals_per_year=("arrivals", "mean"), labelled_per_year=("labelled", "mean"),
        refused_per_year=("refused", "mean"), occupancy_share=("occupancy_share", "mean"),
        days_at_capacity=("days_at_capacity", "mean"), F_per_year=("F", "mean"),
        M_per_year=("M", "mean"), now_per_year=("now", "mean")).to_csv(
            OUT / "finite_center_summary.csv", index=False)

    yearly = pd.read_csv(OUT / "yearly.csv")
    yearly = yearly[yearly.scenario == "S0_unlimited"].groupby(["year", "routing"], as_index=False).agg(
        net_per_day=("net_per_day", "mean"), delay_days=("days_to_label", "mean"),
        F_per_day=("F_per_day", "mean"), M_per_day=("M_per_day", "mean"),
        transport_per_pack=("transport_per_pack", "mean"), util_F=("util_F", "mean"),
        util_R=("util_R", "mean"), unlabelled_end=("unlabelled_end", "mean"))
    equip_cost = pd.read_csv(ROOT / "reports" / "exp5_plan.csv")
    equip_cost = equip_cost[(equip_cost.case == "base")][["year", "equip_total"]]
    equip_cost["equip_per_day"] = equip_cost.equip_total / 365.0
    yearly = yearly.merge(equip_cost[["year", "equip_per_day"]], on="year", how="left")
    yearly["net_per_day"] -= yearly.equip_per_day
    wide = yearly.pivot(index="year", columns="routing")
    rows=[]
    for year in wide.index:
        rows.append({"year":year,
            "R0_net_per_day":wide.loc[year,("net_per_day","R0")],
            "R2_net_per_day":wide.loc[year,("net_per_day","R2")],
            "R2_minus_R0_net_per_day":wide.loc[year,("net_per_day","R2")]-wide.loc[year,("net_per_day","R0")],
            "R0_delay_days":wide.loc[year,("delay_days","R0")],
            "R2_delay_days":wide.loc[year,("delay_days","R2")],
            "R0_F_per_day":wide.loc[year,("F_per_day","R0")],
            "R2_F_per_day":wide.loc[year,("F_per_day","R2")],
            "R0_M_per_day":wide.loc[year,("M_per_day","R0")],
            "R2_M_per_day":wide.loc[year,("M_per_day","R2")],
            "R0_transport_per_pack":wide.loc[year,("transport_per_pack","R0")],
            "R2_transport_per_pack":wide.loc[year,("transport_per_pack","R2")],
            "R0_unlabelled_end":wide.loc[year,("unlabelled_end","R0")],
            "R2_unlabelled_end":wide.loc[year,("unlabelled_end","R2")]})
    pd.DataFrame(rows).to_csv(OUT / "yearly_comparison_s0.csv", index=False)


if __name__ == "__main__":
    main()
