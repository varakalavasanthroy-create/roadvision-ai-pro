param(
    [string]$Python = "python",
    [ValidateRange(1, 1000)][int]$Epochs = 40
)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "../..")).Path
# Never probe CUDA or read the quarantined laptop caches from this launcher.
# The Python entry point independently rejects this exact unapproved mix.
& $Python -B -u (Join-Path $PSScriptRoot 'fit.py') --epochs $Epochs
if ($LASTEXITCODE -ne 0) { throw 'D4 blocked the historical laptop mix. Use the reviewed A400 workflow.' }
