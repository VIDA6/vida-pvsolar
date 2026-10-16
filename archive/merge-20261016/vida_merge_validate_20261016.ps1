$ErrorActionPreference = 'Stop'
Set-Location 'D:\vida-pvsolar'
if ((git branch --show-current).Trim() -ne 'integration/vida-main-20261016') { throw 'Wrong branch' }
if (-not (Test-Path '.git\MERGE_HEAD')) { throw 'Merge not active' }
$unmerged = @(git diff --name-only --diff-filter=U)
if ($unmerged.Count -gt 0) { throw "Still unmerged: $($unmerged -join ', ')" }
$dir = 'D:\VIDA_MERGE_VALIDATION_20261016'
New-Item -ItemType Directory -Path $dir -Force | Out-Null
$whitespace = @(git diff --cached --check 2>&1)
$whitespace | Out-File -FilePath (Join-Path $dir 'whitespace-warnings.txt') -Encoding utf8
Write-Host "Whitespace findings saved: $($whitespace.Count)"
$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) { throw 'Python launcher py not found' }
& py -3.12 -m compileall -q app tests
if ($LASTEXITCODE -ne 0) { throw 'Python syntax compilation failed. Do not commit.' }
$tests = @('tests/test_api.py','tests/test_mcp_wiring.py','tests/test_oauth_rbac.py','tests/test_whop_access_policy.py','tests/test_whop_webhook_verify.py')
$available = @($tests | Where-Object { Test-Path $_ })
$missing = @($tests | Where-Object { -not (Test-Path $_) })
if ($missing.Count -gt 0) { Write-Host "Missing test files: $($missing -join ', ')" }
if ($available.Count -eq 0) { throw 'No focused test files found' }
& py -3.12 -m pytest -q @available 2>&1 | Tee-Object -FilePath (Join-Path $dir 'focused-tests.txt')
$testExit = $LASTEXITCODE
git status --untracked-files=no -sb | Out-File -FilePath (Join-Path $dir 'status-after.txt') -Encoding utf8
Write-Host "Test exit code: $testExit"
Write-Host "Reports: $dir"
if ($testExit -ne 0) { throw 'Focused tests failed. Do not commit.' }
if ($missing.Count -gt 0) { throw 'Some requested test files were missing. Do not commit.' }
Write-Host 'Focused tests passed; no commit or push performed. Full regression remains.'
