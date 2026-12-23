# Starts everything on this computer for trying it out:   .\start.ps1
# Also on a phone in the same Wi-Fi (Expo Go app):         .\start.ps1 -Phone
# Ctrl+C stops everything that this script started. Demo data only, never for real people.
param([switch]$Phone)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$env:PYTHONUTF8 = "1"
$python = "$root\backend\.venv\Scripts\python.exe"
function Test-Port($port) {
  $c = New-Object Net.Sockets.TcpClient
  try { $c.Connect("127.0.0.1", $port); $true } catch { $false } finally { $c.Dispose() }
}
function Invoke-Step($text, $folder, [scriptblock]$job) {
  Write-Host $text
  Push-Location $folder
  try { & $job; if ($LASTEXITCODE) { throw "$text failed" } } finally { Pop-Location }
}

foreach ($p in 8000, 3000) { if (Test-Port $p) { throw "Port $p is already in use. Is the app already running?" } }
if (-not (Test-Path $python)) { Invoke-Step "Installing the backend" "$root\backend" { uv sync } }
if (-not (Test-Path "$root\backend\.env")) { Copy-Item "$root\backend\.env.example" "$root\backend\.env" }
if (-not (Test-Path "$root\web\node_modules")) { Invoke-Step "Installing the website" "$root\web" { npm ci } }

$ownDatabase = $false
if (-not (Test-Port 55432)) {
  $pg = "$root\.local\pgsql\bin\pg_ctl.exe"
  if (-not (Test-Path $pg)) { throw "No PostgreSQL on port 55432. See README.md, part Database." }
  Start-Process $pg -ArgumentList "-D", "`"$root\.local\pgdata`"", "-l", "`"$root\.local\pg.log`"", "-w", "start" -WindowStyle Hidden
  $ownDatabase = $true
  for ($i = 0; $i -lt 60 -and -not (Test-Port 55432); $i++) { Start-Sleep -Milliseconds 500 }
  Start-Sleep 1
}
$running = @()
function Start-Part($name, $folder, $file, $arguments) {
  New-Item -ItemType Directory -Force "$root\.local" | Out-Null
  $script:running += Start-Process $file -ArgumentList $arguments -WorkingDirectory $folder -WindowStyle Hidden -PassThru -RedirectStandardOutput "$root\.local\$name.log" -RedirectStandardError "$root\.local\$name.err.log"
}
try {
  Invoke-Step "Database tables" "$root\backend" { & $python -m alembic upgrade head }
  Invoke-Step "Face models" "$root\backend" { & $python scripts/get_face_models.py }
  $people = & $python "$root\backend\scripts\count_people.py"
  if ($people -eq "0") { Invoke-Step "Demo people" "$root\backend" { & $python scripts/demo_data.py } }

  $address = if ($Phone) { "0.0.0.0" } else { "127.0.0.1" }
  Start-Part "api" "$root\backend" $python "-m uvicorn app.main:app --host $address --port 8000"
  Start-Part "worker" "$root\backend" $python "-m app.worker.local"
  Start-Part "web" "$root\web" "node" "node_modules/next/dist/bin/next dev -p 3000"
  for ($i = 0; $i -lt 60 -and -not ((Test-Port 8000) -and (Test-Port 3000)); $i++) { Start-Sleep -Milliseconds 500 }
  Write-Host ""
  Write-Host "HR website:  http://localhost:3000    sign in as ADMIN1, HR1 or SUP1, code 000000"
  Write-Host "API:         http://localhost:8000/docs"
  Write-Host "Logs:        .local\api.log, worker.log, web.log"
  if ($Phone) {
    if (-not (Test-Path "$root\mobile\node_modules")) { Invoke-Step "Installing the phone app" "$root\mobile" { npm ci } }
    Write-Host "Phone app:   scan the code with Expo Go. Sign in as E1001, code 000000."
    Push-Location "$root\mobile"; try { npx expo start } finally { Pop-Location }
  } else {
    Write-Host "Press Ctrl+C to stop."
    while ($true) {
      Start-Sleep 1
      foreach ($r in $running) { if ($r.HasExited) { throw "A part has stopped. Look in .local\*.err.log" } }
    }
  }
} finally {
  # The tree of each process that this script started, and nothing else
  foreach ($r in $running) { if (-not $r.HasExited) { taskkill /PID $r.Id /T /F | Out-Null } }
  if ($ownDatabase) { & "$root\.local\pgsql\bin\pg_ctl.exe" -D "$root\.local\pgdata" -m fast stop | Out-Null }
}
