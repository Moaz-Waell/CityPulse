# CityPulse H-04 environment check (Windows PowerShell 5+/7+)
# Usage (from repo root):
#   powershell -ExecutionPolicy Bypass -File infra\scripts\check_env.ps1 *> check_env_<yourname>.txt
# Paste the whole output file in the team chat / to the architect.

function Line($t) { Write-Output "`n==== $t ====" }
function Run([string]$cmd, [int]$limit = 15) {
  Write-Output "`$ $cmd"
  try { Invoke-Expression "$cmd 2>&1" | Select-Object -First $limit | ForEach-Object { "$_" } }
  catch { Write-Output "!! FAILED: $cmd -> $($_.Exception.Message)" }
}
function Have($c) { [bool](Get-Command $c -ErrorAction SilentlyContinue) }

Line "Machine"
Write-Output ([System.Environment]::OSVersion.VersionString)
$ram = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB
Write-Output ("RAM_GB={0:N0}" -f $ram)
Run "wsl --status" 10

Line "Git identity (must match a VERIFIED email on your GitHub account)"
Run "git --version"
Write-Output ("user.name  = " + (git config --global user.name))
Write-Output ("user.email = " + (git config --global user.email))
Write-Output ("core.autocrlf = " + (git config --global core.autocrlf))
if (Have gh) { Run "gh auth status" } else { Write-Output "gh CLI not installed (optional but recommended)" }

Line "Docker"
Run "docker version --format 'Client {{.Client.Version}} / Server {{.Server.Version}}'"
Run "docker compose version"
Run "docker info --format 'CPUs={{.NCPU}} MemBytes={{.MemTotal}}'" 3
Run "docker run --rm hello-world" 5
Run "docker run --rm postgis/postgis:18-3.6 postgres --version" 2
Run "docker run --rm redis:8.10 redis-server --version" 2

Line "Python tooling"
Run "uv --version"
Run "uv python list --only-installed" 20

Line "Node"
Run "node --version"
Run "npm --version"

Line "Flutter / Dart / Android"
Run "flutter --version"
Run "dart --version"
Run "flutter doctor -v" 60
Run "flutter emulators"
Run "adb devices"
Run "flutter devices"
$emu = Join-Path $env:LOCALAPPDATA "Android\Sdk\emulator\emulator.exe"
if (Test-Path $emu) { Run "& '$emu' -accel-check" 10 } else { Write-Output "emulator.exe not found at $emu" }

Line "Editors / agents (optional)"
if (Have claude) { Run "claude --version" } else { Write-Output "claude CLI: not found" }
if (Have cursor) { Run "cursor --version" } else { Write-Output "cursor CLI: not found (fine if you use the app)" }
if (Have code)   { Run "code --version" }   else { Write-Output "VS Code CLI: not found" }

Line "Done"
Get-Date
