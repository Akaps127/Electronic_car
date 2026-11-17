import importlib.util
from pathlib import Path

import pandas as pd


def test_completed_rep_upsert_is_idempotent_and_replaces_same_key(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts" / "issue12_followup.py"
    spec = importlib.util.spec_from_file_location("issue12_followup_test", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _atomic_upsert = module._atomic_upsert

    path = tmp_path / "replications.csv"
    keys = ["scenario", "variant", "rep"]
    _atomic_upsert(path, [dict(scenario="S0", variant="P4", rep=0, net=10)], keys)
    _atomic_upsert(path, [dict(scenario="S0", variant="P4", rep=0, net=11),
                          dict(scenario="S0", variant="P4", rep=1, net=12)], keys)
    result = pd.read_csv(path)
    assert len(result) == 2
    assert result.set_index("rep").loc[0, "net"] == 11
    assert result.set_index("rep").loc[1, "net"] == 12
    assert not path.with_suffix(path.suffix + ".tmp").exists()
