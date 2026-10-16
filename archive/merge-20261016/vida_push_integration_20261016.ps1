$ErrorActionPreference='Stop'
Set-Location 'D:\vida-pvsolar'
if((git branch --show-current).Trim() -ne 'integration/vida-main-20261016'){throw 'Unexpected branch'}
if((git rev-parse --short HEAD).Trim() -ne '602d7b1'){throw 'Unexpected HEAD; inspect before pushing'}
if(Test-Path '.git\MERGE_HEAD'){throw 'Merge still active'}
$conflicts=@(git diff --name-only --diff-filter=U)
if($conflicts.Count){throw 'Unresolved conflicts'}
git push -u origin integration/vida-main-20261016
if($LASTEXITCODE -ne 0){throw 'Push failed'}
Write-Host 'PUSHED INTEGRATION BRANCH. main and Render unchanged.'
