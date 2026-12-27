param([int]$Port = 23970, [switch]$SelfTest, [switch]$Attach,
    [string]$Server, [string]$Python)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
$owned = $null
try {
    $inventory = Get-Content validation/virtual_lab/laptop_solver_inventory.json -Raw | ConvertFrom-Json
    if (!$Server) { $Server = $inventory.CARLA.path }
    if (!$Python) {
        $Python = ($inventory.python.PSObject.Properties | Where-Object {$_.Value.carla} | Select-Object -First 1).Name
    }
    if ($SelfTest) { $Python = Join-Path $root '.venv\Scripts\python.exe' }
    if (!$Python -or !(Test-Path -LiteralPath $Python)) { throw 'Missing matching local CARLA Python. Supply -Python.' }
    $env:PYTHONDONTWRITEBYTECODE='1'
    $env:OPENBLAS_NUM_THREADS='1'
    $env:OMP_NUM_THREADS='1'
    $env:ROADVISION_C_TEST_EXE = Join-Path $root 'build\run9a\firmware\test_glasses_safety.exe'
    if (!(Test-Path -LiteralPath $env:ROADVISION_C_TEST_EXE)) { throw 'Build the Run 9A host targets first.' }
    $options = @('--port', $Port)
    if ($SelfTest) { $options += '--self-test' }
    elseif (!$Attach) {
        if (!$Server -or !(Test-Path -LiteralPath $Server)) { throw 'Missing local CARLA server.' }
        if (Get-Process -Name 'CarlaUE4*','CarlaUnreal*' -ErrorAction SilentlyContinue) { throw 'A server already exists. Use a dedicated idle instance with -Attach.' }
        foreach ($p in $Port,($Port+1),($Port+2)) {
            if ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains $p) { throw "Port $p busy" }
        }
        $owned=Start-Process -FilePath $Server -WorkingDirectory (Split-Path -Parent $Server) -WindowStyle Hidden -ArgumentList @('-RenderOffScreen','-dx11','-ResX=320','-ResY=240','-nosound','-unattended','-quality-level=Low',"-carla-rpc-port=$Port") -PassThru
    }
    & $Python -m simulation.virtual_loop.carla_odd @options
    if ($LASTEXITCODE) { throw 'CARLA evidence gate failed. Inspect the run log.' }
} finally {
    if ($owned) {
        Get-CimInstance Win32_Process -Filter "ParentProcessId=$($owned.Id)" | Where-Object {
            $_.Name -like 'Carla*' -and $_.CommandLine -like "*-carla-rpc-port=$Port*"
        } | ForEach-Object { Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue }
        if (!$owned.HasExited) { $owned.Kill($true) }
    }
    Pop-Location
}
