# Installs eniyos/rashy (MIT) into an isolated virtual environment under integrations/rashy/.venv
# so its exact-pinned dependencies never conflict with OmniMind AI's backend/.venv.

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$RashyRoot = Join-Path $RepoRoot "integrations\rashy"
$VenvDir = Join-Path $RashyRoot ".venv"

New-Item -ItemType Directory -Force -Path $RashyRoot | Out-Null

if (-not (Test-Path (Join-Path $VenvDir "Scripts\python.exe"))) {
    Write-Host "Creating isolated venv at $VenvDir ..."
    python -m venv $VenvDir
}

Write-Host "Upgrading pip and installing eniyos/rashy ..."
& (Join-Path $VenvDir "Scripts\python.exe") -m pip install --upgrade pip
& (Join-Path $VenvDir "Scripts\pip.exe") install "git+https://github.com/eniyos/rashy.git"

Write-Host "`nDone! Verify with:"
Write-Host "  `"$VenvDir\Scripts\rashy.exe`" --version"
Write-Host "  `"$VenvDir\Scripts\rashy.exe`" doctor"
