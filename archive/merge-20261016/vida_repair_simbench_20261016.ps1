$ErrorActionPreference='Stop'
Set-Location 'D:\vida-pvsolar'
$py='.\.venv-merge-check\Scripts\python.exe'
if (-not (Test-Path $py)) { throw 'Python venv missing' }
& $py -m pip install --force-reinstall --no-deps 'simbench==1.6.3'
if ($LASTEXITCODE -ne 0) { throw 'simbench reinstall failed' }
& $py -c "import importlib.metadata as m; print('simbench metadata version:',m.version('simbench')); import simbench; print('simbench import: OK')"
if ($LASTEXITCODE -ne 0) { throw 'simbench metadata/import still broken' }
& $py -m pytest -q tests/test_simbench_grid_golden.py --tb=short
if ($LASTEXITCODE -ne 0) { throw 'Simbench focused tests failed; do not commit' }
Write-Host 'SimBench tests passed. Run full regression next. No commit/push performed.'
