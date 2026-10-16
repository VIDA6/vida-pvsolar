# VIDA merge integration - phase 1. No commit, push, stash, or branch changes.
$ErrorActionPreference = 'Stop'
Set-Location 'D:\vida-pvsolar'
$expectedBranch = 'integration/vida-main-20261016'
$branch = (git branch --show-current).Trim()
if ($branch -ne $expectedBranch) { throw "Wrong branch: $branch" }
if (-not (Test-Path '.git\MERGE_HEAD')) { throw 'No active merge found' }
$expected = @(
'.env.example','.gitignore','BUILD_REPORT.md','CHECKSUMS.sha256','Dockerfile','README.md','VERSION',
'app/__init__.py','app/config.py','app/main.py','app/mcp_server.py','app/security.py',
'app/services/earth_engine.py','app/services/forecast.py','app/services/google_solar.py',
'app/services/pv_finance.py','app/services/pvsyst.py','app/services/roof.py',
'docs/ARCHITECTURE.md','docs/DEPLOYMENT.md','docs/MCP.md','docs/SECURITY.md',
'docs/SOURCE_REGISTER.md','requirements-dev.txt','requirements.txt',
'tests/test_api.py','tests/test_mcp_wiring.py'
)
$unmerged = @(git diff --name-only --diff-filter=U)
if ($unmerged.Count -ne 27 -or @($unmerged | Where-Object { $_ -notin $expected }).Count -ne 0) {
 throw "Unexpected conflict set; aborting. Found $($unmerged.Count) files."
}
$backup = 'D:\VIDA_MERGE_VERSIONS_20261016'
if (-not (Test-Path (Join-Path $backup 'local\app\main.py')) -or -not (Test-Path (Join-Path $backup 'remote\app\main.py'))) {
 throw 'Both exported conflict versions must exist before resolution.'
}
$reportDir = 'D:\VIDA_MERGE_VALIDATION_20261016'
New-Item -ItemType Directory -Path $reportDir -Force | Out-Null
# Preserve conflict metadata and audit, including hashes and exact source blobs.
git ls-files -u | Set-Content -Encoding UTF8 (Join-Path $reportDir 'unmerged-index.txt')
git diff --name-only --diff-filter=U | Set-Content -Encoding UTF8 (Join-Path $reportDir 'conflict-list.txt')
foreach ($path in $expected) {
 git checkout --theirs -- $path
 if ($LASTEXITCODE -ne 0) { throw "Checkout failed: $path" }
}
# The remote version is the reviewed integration baseline. The original local branch,
# recovery branch and exported local files remain untouched and available.
git add -- $expected
if ($LASTEXITCODE -ne 0) { throw 'Staging failed' }
$remaining = @(git diff --name-only --diff-filter=U)
if ($remaining.Count -gt 0) { throw "Unresolved conflicts: $($remaining -join ', ')" }
git diff --cached --check
if ($LASTEXITCODE -ne 0) { throw 'Git whitespace check failed' }
$python = Get-Command py -ErrorAction SilentlyContinue
if ($python) {
 & py -3.12 -m compileall -q app tests
 if ($LASTEXITCODE -ne 0) { throw 'Python compilation failed' }
 & py -3.12 -m pytest -q tests/test_api.py tests/test_mcp_wiring.py tests/test_oauth_rbac.py tests/test_whop_access_policy.py tests/test_whop_webhook_verify.py
 $testExit = $LASTEXITCODE
} else {
 $testExit = 127
 Write-Warning 'Python launcher py not found. Tests not executed.'
}
git status --untracked-files=no -sb | Set-Content -Encoding UTF8 (Join-Path $reportDir 'status-after.txt')
Write-Host "Target baseline staged. Test exit code: $testExit"
Write-Host "Reports: $reportDir"
if ($testExit -ne 0) { throw "Tests failed or could not run (exit $testExit). Do NOT commit." }
Write-Host 'Focused tests passed. Merge NOT committed; full regression and review remain.'
