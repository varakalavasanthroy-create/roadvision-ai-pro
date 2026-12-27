param([string]$Exe)
. "$PSScriptRoot\common.ps1"
$solver=Resolve-CollegeExecutable 'ansysedt.exe' 'ansysedt.exe' $Exe
$env:RV9_RESULT=Start-ResultSet 'hfss' $solver
$script=Join-Path $bundle 'rf\radome.py'
$run=Start-Process -FilePath $solver -WorkingDirectory $env:RV9_RESULT -Wait -PassThru -WindowStyle Hidden -ArgumentList "-ng -RunScriptAndExit ""$script"""
if ($run.ExitCode -ne 0) {throw "AEDT exit $($run.ExitCode)"}
Confirm-ResultFile (Join-Path $env:RV9_RESULT 'radome.csv')
$reference=Join-Path $bundle 'rf\openems_s_params.csv'
if (!(Test-Path $reference)) {$reference=Join-Path $bundle 'rf\yee_reference_s_params.csv'}
$baseline=Import-Csv $reference
$comparison=foreach ($sample in Import-Csv (Join-Path $env:RV9_RESULT 'radome.csv')) {
    $r=@($baseline | Where-Object { [double]$_.ghz -eq [double]$sample.ghz -and [double]$_.film_mm -eq [double]$sample.film_mm })
    if ($r.Count -ne 1) {throw 'Frequency or water-film mismatch'}
    [PSCustomObject]@{reference=(Split-Path -Leaf $reference);ghz=$sample.ghz;film_mm=$sample.film_mm;delta_s11_dB=([double]$sample.s11_db-[double]$r[0].s11_db);delta_s21_dB=([double]$sample.s21_db-[double]$r[0].s21_db)}
}
$comparison | Export-Csv -NoTypeInformation -Path (Join-Path $env:RV9_RESULT 'comparison.csv')
