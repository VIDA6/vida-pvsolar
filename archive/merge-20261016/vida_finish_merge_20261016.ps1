$ErrorActionPreference='Stop'
Set-Location 'D:\vida-pvsolar'
$branch=(git branch --show-current).Trim()
if($branch -ne 'integration/vida-main-20261016'){throw "Wrong branch: $branch"}
if(-not (Test-Path '.git\MERGE_HEAD')){throw 'No active merge. Stop.'}
$unmerged=@(git diff --name-only --diff-filter=U)
if($unmerged.Count -gt 0){throw "Unresolved conflicts: $($unmerged -join ', ')"}
$py='.\.venv-merge-check\Scripts\python.exe'
if(-not(Test-Path $py)){throw 'Missing test venv'}
$report='D:\VIDA_MERGE_VALIDATION_20261016'
New-Item -ItemType Directory -Force -Path $report | Out-Null
& $py -m pytest -q --tb=short 2>&1 | Tee-Object -FilePath (Join-Path $report 'premerge-full-tests.txt')
if($LASTEXITCODE -ne 0){throw 'Full tests failed. No commit or push.'}
git diff --cached --stat | Out-File -Encoding utf8 (Join-Path $report 'staged-stat.txt')
git status --short | Out-File -Encoding utf8 (Join-Path $report 'precommit-status.txt')
git commit -m "Merge VIDA full source with GitHub main"
if($LASTEXITCODE -ne 0){throw 'Commit failed; no push'}
Write-Host 'MERGE COMMITTED LOCALLY. Not pushed or deployed.'
git log -1 --format='%h %s'
git status --short
