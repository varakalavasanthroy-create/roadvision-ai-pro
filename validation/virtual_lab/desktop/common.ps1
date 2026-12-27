$ErrorActionPreference = 'Stop'
$bundle=$PSScriptRoot
$results=Join-Path $bundle 'results_from_college_desktop'
New-Item -ItemType Directory -Force -Path $results | Out-Null
function Resolve-CollegeExecutable([string]$Command,[string]$Pattern,[string]$Override) {
    if ($Override) {
        if (!(Test-Path -LiteralPath $Override -PathType Leaf)) {throw "Missing executable $Override"}
        return (Resolve-Path -LiteralPath $Override).Path
    }
    $resolved=Get-Command $Command -CommandType Application -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^(ansys\d{3}|fluent|ansysedt)\.exe$' } | Select-Object -First 1
    if ($resolved) {return $resolved.Source}
    $roots = @((Join-Path $env:ProgramFiles 'ANSYS Inc'),(Join-Path $env:ProgramFiles 'AnsysEM'))
    foreach ($v in Get-ChildItem Env: | Where-Object { $_.Name -match '^(AWP_ROOT|ANSYSEM_ROOT)\d+$' }) { $roots += $v.Value }
    $match = Get-ChildItem -Path $roots -Recurse -File -Filter $Pattern -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match '^(ansys\d{3}|fluent|ansysedt)\.exe$' } |
        Sort-Object FullName -Descending | Select-Object -First 1
    if (!$match) {throw "Missing licensed college installation of $Command. Supply -Exe with the full path."}
    return $match.FullName
}
function Confirm-ResultFile([string]$File) {
    if (!(Test-Path -LiteralPath $File -PathType Leaf) -or (Get-Item -LiteralPath $File).Length -eq 0) {
        throw "Missing solver output $File"
    }
}
function Start-ResultSet([string]$Name,[string]$Binary) {
    $work=Join-Path $results $Name
    if (Test-Path -LiteralPath $work) {throw "Archive prior results first. Existing folder $work"}
    New-Item -ItemType Directory -Path $work | Out-Null
    (Get-Item -LiteralPath $Binary).VersionInfo | Select-Object ProductName,ProductVersion,FileVersion | ConvertTo-Json | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $work 'version.json')
    return $work
}
