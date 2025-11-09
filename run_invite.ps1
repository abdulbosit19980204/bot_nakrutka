$ErrorActionPreference = "Stop"

$workspace = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $workspace

$venvScripts = Join-Path $workspace ".venv\Scripts"
$activatePath = Join-Path $venvScripts "Activate.ps1"

if (-not (Test-Path $activatePath)) {
    Write-Error "Virtual environment not found at $activatePath. Please create it first (py -3 -m venv .venv)."
    exit 1
}

& $activatePath

$envFile = Join-Path $workspace "sample.env"
if (-not (Test-Path $envFile)) {
    Write-Warning "sample.env bulunmadi. Agar .env bilan ishlamoqchi bo‘lsangiz, parametrni moslang."
}

$command = @(
    "python",
    "invite_members.py",
    "--env-file", "sample.env",
    "--delay", "15",
    "--random-jitter", "10",
    "--cooldown-every", "40",
    "--cooldown-seconds", "900",
    "--max-per-target", "250",
    "--auto-wait"
)

$commandLine = $command -join " "
Write-Host "Running: $commandLine" -ForegroundColor Cyan
& "python" @($command[1..($command.Length - 1)])

