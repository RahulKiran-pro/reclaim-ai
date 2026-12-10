$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

Write-Host "Building frontend production bundle..."
Set-Location "$root\frontend"
npm run typecheck
npm run lint
npm test
npm run build

Write-Host "Running backend lint and tests..."
Set-Location "$root\backend"
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing -m "not live_gemini and not firestore_emulator"

Write-Host "Build and verification complete."
