$ErrorActionPreference = 'Stop'
$workspace = Split-Path -Parent $PSScriptRoot
$nodeDirectory = Get-ChildItem -LiteralPath (Join-Path $workspace '.tools') -Directory -Filter 'node-*-win-x64' -ErrorAction SilentlyContinue | Select-Object -First 1
if ($nodeDirectory) { $env:Path = "$($nodeDirectory.FullName);$env:Path" }
$pythonExe = Join-Path $workspace 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonExe)) { throw 'Install backend dependencies first; see README.md.' }
$nodeCommand = (Get-Command node.exe -ErrorAction Stop).Source
$runtimeDirectory = Join-Path $workspace '.runtime'
New-Item -ItemType Directory -Force -Path $runtimeDirectory | Out-Null
foreach ($port in @(8000, 5173)) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) { throw "Port $port is in use. Stop the existing service or use its running instance." }
}
$backend = Start-Process -FilePath $pythonExe -ArgumentList '-m','uvicorn','app.launcher:create_app','--factory','--host','127.0.0.1','--port','8000','--no-access-log' -WorkingDirectory (Join-Path $workspace 'backend') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtimeDirectory 'backend.log') -RedirectStandardError (Join-Path $runtimeDirectory 'backend-error.log')
$frontend = Start-Process -FilePath $nodeCommand -ArgumentList 'node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5173','--strictPort' -WorkingDirectory (Join-Path $workspace 'frontend') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtimeDirectory 'frontend.log') -RedirectStandardError (Join-Path $runtimeDirectory 'frontend-error.log')
@{ backend = $backend.Id; frontend = $frontend.Id; backendPath = $pythonExe; frontendPath = $nodeCommand } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $runtimeDirectory 'processes.json')
Write-Output 'LifeGuard AI starting at http://localhost:5173. Logs: .runtime. Stop with scripts/stop.ps1.'
