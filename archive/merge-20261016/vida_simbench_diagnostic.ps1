$ErrorActionPreference='Continue'
Set-Location 'D:\vida-pvsolar'
$py='.\.venv-merge-check\Scripts\python.exe'
& $py -m pytest tests/test_simbench_grid_golden.py --collect-only -vv --tb=long 2>&1 | Tee-Object -FilePath '.\simbench_collection_diagnostic.txt'
Write-Host "COLLECTION_EXIT=$LASTEXITCODE"
