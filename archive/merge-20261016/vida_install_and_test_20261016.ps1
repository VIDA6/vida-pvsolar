$ErrorActionPreference='Stop'
Set-Location 'D:\vida-pvsolar'
if ((git branch --show-current).Trim() -ne 'integration/vida-main-20261016') { throw 'Wrong branch' }
$venv='D:\vida-pvsolar\.venv-merge-check'
if (-not (Test-Path "$venv\Scripts\python.exe")) { & py -3.12 -m venv $venv; if ($LASTEXITCODE -ne 0) { throw 'venv creation failed' } }
$python="$venv\Scripts\python.exe"
& $python -m pip install --disable-pip-version-check -r requirements.txt -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dependency conflicts found' }
& $python -m pytest -q tests/test_api.py tests/test_mcp_wiring.py tests/test_whop_access_policy.py tests/test_whop_webhook_verify.py
if ($LASTEXITCODE -ne 0) { throw 'Focused tests failed; do not commit' }
Write-Host 'Focused tests passed. No commit or push performed.'
