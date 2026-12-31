param(
    [string]$Python = "python",
    [ValidateRange(1, 1000)][int]$Epochs = 40
)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "../..")).Path
$work = Join-Path $root "build/full_virtual_prehardware_v3"
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:HF_HUB_OFFLINE = "1"
$env:PYTHONPATH = $root
foreach ($inputPath in @("mix.json", "head.npz", "features", "../rnd_5agent_prehardware/trained34.onnx")) {
    if (!(Test-Path -LiteralPath (Join-Path $work $inputPath))) { throw "Missing private local input $inputPath" }
}
& $Python -B -c "import torch; assert torch.cuda.is_available(), 'Local CUDA device required'"
if ($LASTEXITCODE -ne 0) { throw 'CUDA check failed' }
& $Python -B -u (Join-Path $PSScriptRoot 'fit.py') --epochs $Epochs
if ($LASTEXITCODE -ne 0) { throw 'Adapter training failed' }
