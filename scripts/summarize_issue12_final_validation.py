from __future__ import annotations

import csv
import json
import math
import statistics
from pathlib import Path

from scipy.stats import t

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "improvement_12" / "final_validation"
RAW = OUT / "raw"
EXP = RAW / "issue12_followup_experiments.csv"
YEARLY = RAW / "issue12_followup_yearly.csv"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    if fields is None:
        fields = list(rows[0]) if rows else []
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def f(row: dict, key: str) -> float:
    return float(row[key])


def build_pairs(rows: list[dict[str, str]], scenario: str, variants: list[str], reps: list[int]) -> list[dict]:
    indexed = {(r["scenario"], r["variant"], int(r["rep"])): r for r in rows}
    output = []
    for rep in reps:
        if not all((scenario, variant, rep) in indexed for variant in variants):
            continue
        group = {v: indexed[(scenario, v, rep)] for v in variants}
        item = {"scenario": scenario, "rep": rep, "seed_root": group[variants[0]]["seed_root"]}
        metrics = [
            "terminal_excluded_net", "net_terminal_per_day", "days_to_label", "refusal_rate",
            "F_per_day", "M_per_day", "solve_mean", "solve_max", "process_cpu_seconds", "peak_rss_mb",
            "accounting_error_per_day",
        ]
        for v, row in group.items():
            for metric in metrics:
                item[f"{v}_{metric}"] = row.get(metric, "")
        for left, right in zip(variants[1:], variants[:1]):
            for metric in metrics:
                try:
                    item[f"{left}_minus_{right}_{metric}"] = f(group[left], metric) - f(group[right], metric)
                except (ValueError, TypeError, KeyError):
                    item[f"{left}_minus_{right}_{metric}"] = ""
        if "C2-B" in group:
            for other in ("C2-Base", "P4"):
                for metric in metrics:
                    try:
                        item[f"C2-B_minus_{other}_{metric}"] = f(group["C2-B"], metric) - f(group[other], metric)
                    except (ValueError, TypeError, KeyError):
                        item[f"C2-B_minus_{other}_{metric}"] = ""
        output.append(item)
    return output


def summarize(values: list[float]) -> dict:
    n = len(values)
    mean = statistics.mean(values) if n else math.nan
    sd = statistics.stdev(values) if n > 1 else math.nan
    half = float(t.ppf(0.975, n - 1) * sd / math.sqrt(n)) if n > 1 else math.nan
    return {"n": n, "mean": mean, "sd": sd, "ci95_low": mean - half, "ci95_high": mean + half,
            "positive_pairs": sum(x > 0 for x in values), "negative_pairs": sum(x < 0 for x in values),
            "zero_pairs": sum(x == 0 for x in values)}


def main() -> None:
    experiments = read_csv(EXP)
    yearly = read_csv(YEARLY)
    s0_reps = sorted({int(r["rep"]) for r in experiments if r["scenario"] == "S0_7yr"})
    s1_reps = sorted({int(r["rep"]) for r in experiments if r["scenario"] == "S1"})

    s0 = build_pairs(experiments, "S0_7yr", ["P4", "C2-Base", "C2-B"], s0_reps)
    s1_variants = ["P4", "C2-Base"]
    if any(r["scenario"] == "S1" and r["variant"] == "C2-B" for r in experiments):
        s1_variants.append("C2-B")
    s1 = build_pairs(experiments, "S1", s1_variants, s1_reps)
    write_csv(OUT / "issue12_s0_paired.csv", s0)
    write_csv(OUT / "issue12_s1_paired.csv", s1)
    s0_yearly = [r for r in yearly if r["scenario"] == "S0_7yr"]
    write_csv(OUT / "issue12_s0_yearly.csv", s0_yearly)

    summaries = {}
    for col, label in [
        ("C2-B_minus_C2-Base_terminal_excluded_net", "S0 C2-B minus C2-Base net, terminal excluded"),
        ("C2-B_minus_P4_terminal_excluded_net", "S0 C2-B minus P4 net, terminal excluded"),
        ("C2-Base_minus_P4_terminal_excluded_net", "S0 C2-Base minus P4 net, terminal excluded"),
    ]:
        summaries[label] = summarize([float(r[col]) for r in s0 if r.get(col, "") != ""])
    for col, label in [
        ("C2-Base_minus_P4_terminal_excluded_net", "S1 C2-Base minus P4 net, terminal excluded"),
        ("C2-Base_minus_P4_net_terminal_per_day", "S1 C2-Base minus P4 net, terminal included"),
    ]:
        summaries[label] = summarize([float(r[col]) for r in s1 if r.get(col, "") != ""])
    if "C2-B" in s1_variants:
        for col, label in [
            ("C2-B_minus_P4_terminal_excluded_net", "S1 C2-B minus P4 net, terminal excluded"),
            ("C2-B_minus_P4_net_terminal_per_day", "S1 C2-B minus P4 net, terminal included"),
            ("C2-B_minus_C2-Base_terminal_excluded_net", "S1 C2-B minus C2-Base net, terminal excluded"),
            ("C2-B_minus_C2-Base_net_terminal_per_day", "S1 C2-B minus C2-Base net, terminal included"),
        ]:
            summaries[label] = summarize([float(r[col]) for r in s1 if r.get(col, "") != ""])

    out = {"generated_from": str(EXP.relative_to(ROOT)), "confidence_interval": "two-sided paired Student t, 95%",
           "s0_reps": s0_reps, "s1_reps": s1_reps, "summaries": summaries}
    (OUT / "issue12_paired_summary.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
