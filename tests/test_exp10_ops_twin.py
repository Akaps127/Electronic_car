import importlib.util
import os
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "exp10_ops_twin.py"
SPEC = importlib.util.spec_from_file_location("exp10_ops_twin", SCRIPT)
exp10 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(exp10)


def test_exp10_can_write_validation_runs_outside_the_official_results(tmp_path, monkeypatch):
    output = tmp_path / "m12-validation"
    monkeypatch.delenv("M12_EXP10_OUTPUT_DIR", raising=False)
    args = exp10.build_parser().parse_args(["A", "--quick", "--output-dir", str(output)])
    exp10.configure_output(args.output_dir)

    assert exp10.OUT == output
    assert exp10.RAW == output / "raw"
    assert exp10.OUT != SCRIPT.parents[1] / "reports" / "exp10_ops_twin"
    assert os.environ["M12_EXP10_OUTPUT_DIR"] == str(output)


def test_exp10_manifest_identifies_code_and_input_files():
    manifest = exp10.reproducibility_hashes()

    assert "scripts/exp10_ops_twin.py" in manifest["code_sha256"]
    assert "src/battery_triage/m9_twin/network_twin.py" in manifest["code_sha256"]
    assert "src/battery_triage/m12_ops/ops_twin.py" in manifest["code_sha256"]
    assert "data/derived/twin_pools/net_base.npz" in manifest["input_sha256"]
    assert all(len(value) == 64 for group in manifest.values() for value in group.values())
