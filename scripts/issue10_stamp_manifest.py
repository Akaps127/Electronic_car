"""Record immutable hashes for the Issue 10 run inputs and analysis code."""
import hashlib,json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"reports"/"issue10"


def hashes(paths):
    return {p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in paths}


def main():
    base=["src/battery_triage/m9_twin/network_twin.py",
        "src/battery_triage/m10_network/saa.py",
        "scripts/issue10_accounting.py","scripts/issue10_finalize.py",
        "scripts/issue10_operating_tables.py","scripts/issue10_make_figures.py",
        "data/derived/twin_pools/net_base.npz","reports/exp5_plan.csv",
        "reports/exp5_centers.csv","reports/exp7_main.csv",
        "reports/issue06_storage/replications.csv","reports/issue06_storage/center_yearly.csv",
        "reports/issue11_r2/c1_routing_paired.csv"]
    p=OUT/"run_manifest.json"
    data=json.loads(p.read_text(encoding="utf-8"));data["sha256"]=hashes(base)
    p.write_text(json.dumps(data,indent=2),encoding="utf-8")
    lp=OUT/"lambda_route_zero_manifest.json"
    if lp.exists():
        lm=json.loads(lp.read_text(encoding="utf-8"))
        lm["sha256"]=hashes(["scripts/issue10_lambda_route_ablation.py",
            "src/battery_triage/m9_twin/network_twin.py","reports/exp5_centers.csv",
            "reports/exp5_plan.csv","reports/issue11_r2/stress_replications.csv"])
        lp.write_text(json.dumps(lm,indent=2),encoding="utf-8")


if __name__=="__main__":main()
