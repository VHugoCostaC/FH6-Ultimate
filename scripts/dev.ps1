# FH6 Ultimate - development: API with reload on 127.0.0.1:8765 and the Vite dev server on 127.0.0.1:5173.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$api = Start-Process -PassThru -NoNewWindow uv -ArgumentList "run", "fh6", "serve", "--reload"
try {
    Push-Location web
    npm run dev
} finally {
    Pop-Location
    if ($api -and -not $api.HasExited) { Stop-Process -Id $api.Id }
}
