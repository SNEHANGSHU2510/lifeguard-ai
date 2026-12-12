$ErrorActionPreference = 'Stop'
$workspace = Split-Path -Parent $PSScriptRoot
$processFile = Join-Path $workspace '.runtime\processes.json'
if (-not (Test-Path -LiteralPath $processFile)) { Write-Output 'No saved LifeGuard processes.'; exit }
$savedProcesses = Get-Content -LiteralPath $processFile -Raw | ConvertFrom-Json
foreach ($name in @('backend','frontend')) {
    $savedProcess = Get-Process -Id $savedProcesses.$name -ErrorAction SilentlyContinue
    $expectedPath = $savedProcesses."${name}Path"
    if ($savedProcess -and $savedProcess.Path -eq $expectedPath) { Stop-Process -Id $savedProcess.Id }
}
Remove-Item -LiteralPath $processFile
Write-Output 'LifeGuard development services stopped.'
