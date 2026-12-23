# Offline setup. Run from PowerShell, with the repository's existing Python environment.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $root
try {
    $env:Path = "$root\.venv\Scripts;$HOME\.local\bin;$env:Path"
    $env:PIP_NO_INDEX = '1'
    $env:PYTHONUTF8 = '1'
    foreach ($name in 'python','cmake','ninja','kicad-cli','ngspice','openscad','matlab','fluent','west','ccx') {
        $tool = Get-Command $name -ErrorAction SilentlyContinue
        if ($tool) { Write-Host "$name  $($tool.Source)" } else { Write-Host "$name  absent from PATH" }
    }
    function Invoke-RoadVisionLocal {
        param([string]$Program, [string[]]$Arguments)
        & $Program @Arguments
        if ($LASTEXITCODE -ne 0) { throw "$Program failed ($LASTEXITCODE)" }
    }
    if (!(Test-Path -LiteralPath 'build/glasses/CMakeCache.txt')) {
        $flags = @('-S','glasses/firmware_c','-B','build/glasses','-G','Ninja','-DCMAKE_BUILD_TYPE=Release')
        $zig = Get-Command python-zig -ErrorAction SilentlyContinue
        if ($zig) { $flags += @("-DCMAKE_C_COMPILER=$($zig.Source)",'-DCMAKE_C_COMPILER_ARG1=cc') }
        Invoke-RoadVisionLocal 'cmake' $flags
    }
    Invoke-RoadVisionLocal 'cmake' @('--build','build/glasses')
    Invoke-RoadVisionLocal 'ctest' @('--test-dir','build/glasses','--output-on-failure')
    foreach ($module in @('hardware.spice.validate','hardware.spice.transient_reference','mechanical.cad.opensource.mass_cog_budget_verifier',
        'mechanical.ansys.thermal_cfd.prepost','mechanical.ansys.rf_hfss_openems.awr2944_asa_radome_openems',
        'mechanical.ansys.structural_fea.prepost','research.scripts.fetch_research_corpus')) {
        Invoke-RoadVisionLocal 'python' @('-m',$module)
    }
    # Fusion discovers one same-named Python file and manifest per script folder.
    $fusion = Join-Path $root 'build/fusion360'
    New-Item -ItemType Directory -Path $fusion -Force | Out-Null
    Copy-Item -LiteralPath 'mechanical/cad/budget.json' -Destination $fusion
    foreach ($script in Get-ChildItem -Path 'mechanical/cad/fusion360/build_*.py') {
        $folder = Join-Path $fusion $script.BaseName
        New-Item -ItemType Directory -Path $folder -Force | Out-Null
        Copy-Item -LiteralPath $script.FullName -Destination $folder
        $manifest = Join-Path $folder ($script.BaseName + '.manifest')
        '{"autodeskProduct":"Fusion360","type":"script","author":"RoadVision","description":{"":"Architecture C envelope"},"version":"1.0.0","supportedOS":"windows|mac","editEnabled":true}' | Set-Content -LiteralPath $manifest -Encoding ASCII
    }
    Invoke-RoadVisionLocal 'python' @('scripts/check_license_firewall.py','--root','.','--strict')
} finally {
    Pop-Location
}
