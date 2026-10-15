# D1 only. Existing tests use pytest tmp_path for synthetic SQLite.
# No migrations/backfills/deployments or application code changes.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath 'D:\vida-pvsolar'
$env:MARKET_TIMEZONE = 'Asia/Tehran'
$python = '.\.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) { throw 'Python .venv missing' }
foreach ($required in @('tests\test_wave2_batch_d_d1_red_acceptance.py','tests\test_wave2_batch_d_d1_verified_contracts.py')) {
    if (!(Test-Path -LiteralPath $required)) { throw "Missing D1 test: $required" }
}
$stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$logDir = Join-Path (Get-Location) "docs\source_review\D1_RUN_LOGS_$stamp"
New-Item -ItemType Directory -Path $logDir -Force | Out-Null
& git rev-parse HEAD 2>&1 | Out-File -FilePath (Join-Path $logDir 'git-head.txt')
& git status --short 2>&1 | Out-File -FilePath (Join-Path $logDir 'git-status-before.txt')
Write-Host "Baseline run starting. Logs: $logDir"
& $python -m pytest -q --ignore=tests/test_wave2_batch_d_d1_red_acceptance.py --ignore=tests/test_wave2_batch_d_d1_verified_contracts.py --maxfail=1 --tb=short 2>&1 | Tee-Object -FilePath (Join-Path $logDir 'baseline-full.log')
$baseline = $LASTEXITCODE
Write-Host 'Combined D1 run starting'
& $python -m pytest tests/test_wave2_batch_d_d1_red_acceptance.py tests/test_wave2_batch_d_d1_verified_contracts.py -q --tb=long 2>&1 | Tee-Object -FilePath (Join-Path $logDir 'd1-full.log')
$d1 = $LASTEXITCODE
@{
  timestamp_utc = (Get-Date).ToUniversalTime().ToString('o')
  baseline_exit_code = $baseline
  d1_exit_code = $d1
  note = 'RED test failures must be classified; a failing D1 exit does not mean a regression.'
} | ConvertTo-Json | Out-File -FilePath (Join-Path $logDir 'summary.json') -Encoding utf8
& git status --short 2>&1 | Out-File -FilePath (Join-Path $logDir 'git-status-after.txt')
Write-Host "DONE: $logDir"
Write-Host "Baseline exit=$baseline, D1 exit=$d1"
