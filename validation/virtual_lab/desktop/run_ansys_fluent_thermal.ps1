param([string]$Exe)
. "$PSScriptRoot\common.ps1"
$solver=Resolve-CollegeExecutable 'fluent.exe' 'fluent.exe' $Exe
$work=Start-ResultSet 'fluent' $solver
Copy-Item -Path "$bundle\thermal_cfd\*" -Destination $work -Recurse
Push-Location $work
try {
    $run=Start-Process -FilePath $solver -WorkingDirectory $work -Wait -PassThru -WindowStyle Hidden -ArgumentList '3ddp -g -t1 -i glasses_thermal_fluent.jou' -RedirectStandardOutput "$work\console.log" -RedirectStandardError "$work\error.log"
    if ($run.ExitCode -ne 0) {throw "Fluent exit $($run.ExitCode)"}
    Confirm-ResultFile 'skin-38C_5625.txt'
    Confirm-ResultFile 'result-38C_5625.dat.h5'
    if (Select-String -Path console.log -Pattern 'Error:|invalid command|unbound variable') {throw 'Review Fluent console.log before accepting results'}
} finally {Pop-Location}
