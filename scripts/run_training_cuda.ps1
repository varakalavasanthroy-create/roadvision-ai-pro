[CmdletBinding()]
param(
    [string]$Python = "python",
    [ValidateRange(1,10000)][int]$Epochs = 100,
    [string]$Release = "",
    [ValidateSet("yolox","rtdetr")][string]$Model = "yolox",
    [Alias("-profile")][ValidateSet("rtx_a400_4gb")][string]$Profile,
    [Alias("dry-run","-dry-run")][switch]$DryRun,
    [Alias("no-gradient-checkpointing","-no-gradient-checkpointing")][switch]$NoGradientCheckpointing,
    [string]$Registry, [string]$Pin, [string]$Weights, [string]$Out
)
$ErrorActionPreference = "Stop"
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $env:PYTHONDONTWRITEBYTECODE = "1"
    if ($Profile) {
        if ($PSBoundParameters.ContainsKey("Model")) { throw "A400 profile requires R34" }
        if (!$Release -or !$Registry -or !$Pin -or !$Weights -or !$Out) {
            throw "D4 requires -Release, -Registry, -Pin, -Weights and -Out even for -DryRun"
        }
        & $Python -m ml.training.roadvision_train_pipeline --check-firewall
        if ($LASTEXITCODE) { throw "Firewall failed" }
        $options = @("--profile", "rtx_a400_4gb", "--data", $Release, "--registry", $Registry,
                     "--pin", $Pin, "--weights", $Weights, "--out", $Out, "--epochs", $Epochs)
        if ($DryRun) { $options += "--dry-run" }
        if ($NoGradientCheckpointing) { $options += "--no-gradient-checkpointing" }
        & $Python -m ml.training.a400 @options
        if ($LASTEXITCODE) { throw "A400 preflight, memory probe or training failed" }
        return
    }
    if ($DryRun -or $NoGradientCheckpointing -or $Registry -or $Pin -or $Weights -or $Out) {
        throw "Specify -Profile rtx_a400_4gb for these options"
    }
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
