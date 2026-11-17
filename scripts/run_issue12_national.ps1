$ErrorActionPreference = 'Stop'
$env:PYTHONPATH = 'src'
$env:OPENBLAS_NUM_THREADS = '1'
uv run --active python scripts/issue12_followup.py --scenarios S0_7yr --variants C2-Base,C2-B --reps 1
exit $LASTEXITCODE
