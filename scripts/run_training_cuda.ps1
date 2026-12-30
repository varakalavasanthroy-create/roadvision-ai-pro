param(
    [string]$Python = "python",
    [ValidateRange(1,10000)][int]$Epochs = 100,
    [string]$Release = "",
    [ValidateSet("yolox","rtdetr")][string]$Model = "yolox"
)
$ErrorActionPreference = "Stop"
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $env:PYTHONDONTWRITEBYTECODE = "1"
    & $Python -c 'import torch; assert torch.cuda.is_available(), "CUDA runtime required"'
    if ($LASTEXITCODE) { throw "CUDA preflight failed" }
    $pipeline = "ml.training.roadvision_train_pipeline"
    & $Python -m $pipeline --check-firewall
    if ($LASTEXITCODE) { throw "Firewall failed" }
    $options = @("--train-$Model", "--epochs", $Epochs, "--size", "640", "--device", "cuda", "--export-onnx")
    if ($Release) { $options += @("--release", $Release) }
    else { Write-Warning "Synthetic pipeline exercise only. No reviewed release selected." }
    & $Python -m $pipeline @options
    if ($LASTEXITCODE) { throw "Training or export failed" }
} finally { Pop-Location }
