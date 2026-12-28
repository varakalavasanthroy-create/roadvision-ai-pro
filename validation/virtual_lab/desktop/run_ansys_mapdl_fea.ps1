param([string]$Exe)
. "$PSScriptRoot\common.ps1"
$solver=Resolve-CollegeExecutable 'ansys*.exe' 'ANSYS???.exe' $Exe
$work=Start-ResultSet 'mapdl' $solver
Push-Location $work
try {
    foreach ($deck in 'glasses_frame_fit_apdl','pod_mount_120kmh_apdl') {
        $inputDeck=Join-Path $bundle "structural_fea\$deck.mac"
        $run=Start-Process -FilePath $solver -WorkingDirectory $work -Wait -PassThru -WindowStyle Hidden -ArgumentList "-b -np 2 -j $deck -i ""$inputDeck"" -o $deck.out"
        if ($run.ExitCode -ne 0) {throw "MAPDL exit $($run.ExitCode)"}
        Confirm-ResultFile "$deck.out"
        if (Select-String -Path "$deck.out" -Pattern '\*{3}\s*ERROR\s*\*{3}') {throw "Review $deck.out"}
    }
    Confirm-ResultFile 'fit_metrics.csv'
    Confirm-ResultFile 'fit_modal.csv'
    Confirm-ResultFile 'mount_metrics.csv'
} finally {Pop-Location}
