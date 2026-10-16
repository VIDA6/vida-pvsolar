$ErrorActionPreference = 'Stop'
Set-Location 'D:\vida-pvsolar'
$python = '.\.venv-merge-check\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Missing isolated Python environment' }
if ((git branch --show-current).Trim() -ne 'integration/vida-main-20261016') { throw 'Unexpected Git branch' }
if (-not (Test-Path '.git\MERGE_HEAD')) { throw 'Merge is not active; inspect state before proceeding' }
$dir='D:\VIDA_MERGE_VALIDATION_20261016'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
& $python -m compileall -q app tests
if ($LASTEXITCODE -ne 0) { throw 'Syntax compilation failed' }
& $python -m pytest -q --tb=short 2>&1 | Tee-Object -FilePath (Join-Path $dir 'full-pytest.txt')
$code=$LASTEXITCODE
git status --short | Out-File -Encoding utf8 (Join-Path $dir 'git-status.txt')
git diff --name-only --diff-filter=U | Out-File -Encoding utf8 (Join-Path $dir 'unmerged.txt')
Write-Host "Full pytest exit: $code"
Write-Host "Report: $dir\full-pytest.txt"
if ($code -ne 0) { throw 'Full regression failed; no commit/push' }
Write-Host 'Full tests passed; merge still requires local/remote functionality audit. No commit/push performed.'
