from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue08_p4_cost_lambda" / "issue08d_accounting"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    preflight_path = OUT / "preflight_snapshot.json"
    preflight = json.loads(preflight_path.read_text(encoding="utf-8"))
    protected = {}
    for rel, before in preflight["input_sha256"].items():
        path = ROOT / rel
        now = sha(path) if path.exists() else None
        protected[rel] = {"before_sha256": before, "current_sha256": now,
                          "same_as_preflight": before.lower() == now.lower() if now else False}
    ledger = protected.get("reports/ledger.csv", {})
    status = subprocess.run(["git", "status", "--short"], cwd=ROOT, text=True,
                            encoding="utf-8", errors="replace", capture_output=True,
                            check=True).stdout.splitlines()
    artifacts = {}
    for path in sorted(OUT.iterdir()):
        if path.is_file() and path.name != "issue08d_manifest.json":
            artifacts[path.name] = {"bytes": path.stat().st_size, "sha256": sha(path)}
    data = {
        "created_local": datetime.now().astimezone().isoformat(),
        "repository": str(ROOT),
        "git_head": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                    encoding="utf-8", capture_output=True, check=True).stdout.strip(),
        "git_branch": subprocess.run(["git", "branch", "--show-current"], cwd=ROOT, text=True,
                                      encoding="utf-8", capture_output=True, check=True).stdout.strip(),
        "preflight_head": preflight["head"],
        "isolation_worktree": r"D:\종설 최종_전기차\audit-worktrees\issue08d-accounting",
        "isolation_branch": "codex/issue08d-accounting",
        "python": platform.python_version(),
        "experiment": {"days": 2557, "years": list(range(2027, 2034)), "seed": 71,
                       "replications_per_arm": 30, "arms": ["R1_lambda0", "R1_C1lambda",
                                                                  "R2_lambda0", "R2_C1lambda"],
                       "new_simulation_runs": 120, "same_seed_verification_runs": 1,
                       "storage": {"KECO_SH": 1253, "KECO_HS": 1253, "KECO_JE": 1253,
                                   "KECO_DS": 1252, "POHANG": 3000}},
        "tests": {"command": "python -m pytest -q", "result": "46 passed"},
        "ledger": {"touched_by_this_task": False,
                   "preflight_sha256": ledger.get("before_sha256"),
                   "current_sha256": ledger.get("current_sha256"),
                   "same_hash_as_preflight": ledger.get("same_as_preflight")},
        "preflight_protected_hashes": protected,
        "git_status_at_finalize": status,
        "artifacts": artifacts,
    }
    (OUT / "issue08d_manifest.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {OUT / 'issue08d_manifest.json'}")
    changed = [p for p, row in protected.items() if not row["same_as_preflight"]]
    print("Protected files with hash changes since 8-D preflight:", changed)


if __name__ == "__main__":
    main()
