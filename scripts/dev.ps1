$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

Write-Host "Starting Reclaim AI Backend (http://127.0.0.1:8080)..."
$backendJob = Start-Process -FilePath "$root\backend\.venv\Scripts\python.exe" `
  -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8080", "--reload" `
  -WorkingDirectory "$root\backend" -PassThru

Write-Host "Starting Reclaim AI Frontend Dev Server (http://127.0.0.1:5173)..."
try {
  Set-Location "$root\frontend"
  npm run dev
} finally {
  if ($backendJob -and !$backendJob.HasExited) {
    Stop-Process -Id $backendJob.Id -Force
  }
}
