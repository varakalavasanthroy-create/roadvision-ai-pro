# Synthetic auxiliary experiment only. No network or dataset arguments.
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Push-Location -LiteralPath $root
try {
    $env:HF_HUB_OFFLINE = "1"
    python scripts/check_license_firewall.py --root . --strict
    if ($LASTEXITCODE -ne 0) { throw "Firewall refused launch" }
    python -m ml.training.surface_v4
    if ($LASTEXITCODE -ne 0) { throw "CUDA training failed" }
} finally {
    Pop-Location
}
