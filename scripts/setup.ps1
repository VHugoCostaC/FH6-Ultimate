# FH6 Ultimate - one-time setup on Windows 11 (PowerShell). No admin rights needed.
# Prerequisites: uv (https://docs.astral.sh/uv/) and Node.js 22+ LTS (20.19+ also works).
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "uv not found. Install it: winget install astral-sh.uv" }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw "Node.js not found. Install it: winget install OpenJS.NodeJS.LTS" }

uv sync
Push-Location web
npm ci
npm run build
Pop-Location
Write-Host "Setup done. Next: uv run fh6 data fetch   then   uv run fh6 serve   and open http://127.0.0.1:8765"
