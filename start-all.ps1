# ClaimDesk — start all three apps in separate windows (Windows).
# Usage:  powershell -NoProfile -ExecutionPolicy Bypass -File start-all.ps1
# or just double-click start-all.cmd.

$root = $PSScriptRoot

function Start-AppWindow($Title, $Command, $WorkDir) {
    Start-Process powershell -ArgumentList @(
        '-NoExit', '-NoProfile', '-ExecutionPolicy', 'Bypass',
        '-Command', "Set-Location '$WorkDir'; Write-Host '== $Title ==' -ForegroundColor Magenta; $Command"
    ) -WindowStyle Normal
}

# 1. Backend (FastAPI on :8000, seeds SQLite on first start)
Start-AppWindow 'ClaimDesk backend :8000' `
    'python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000' `
    $root

# 2. Customer app (React on :3000)
Start-AppWindow 'ClaimDesk customer app :3000' `
    'npm run dev' `
    (Join-Path $root 'customer-app')

# 3. Ops app (React on :3001)
Start-AppWindow 'ClaimDesk ops app :3001' `
    'npm run dev' `
    (Join-Path $root 'ops-app')

Write-Host ''
Write-Host 'Started:'
Write-Host '  backend  http://localhost:8000  (API docs at /docs)'
Write-Host '  customer http://localhost:3000'
Write-Host '  ops      http://localhost:3001'
Write-Host 'Each app runs in its own window; close the windows to stop them.'
