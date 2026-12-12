param([switch]$Offline)
. "$PSScriptRoot\Environment.ps1"
$timing = @()
if ($Offline) {
    # Run identical frame steps even on a busy development GPU.
    $timing = @('-UseFixedTimeStep','-FPS=30','-ini:Engine:[/Script/Engine.AutomationTestSettings]:DefaultInteractiveFramerate=1',
        '-ini:Engine:[ConsoleVariables]:r.Streaming.PoolSize=256','-ini:Engine:[ConsoleVariables]:r.Shadow.MaxResolution=1024')
}
$env:UE_SKIP_UBT_SDK_SETUP = '1'
$testLog = Join-Path $logDir 'Verify.log'
$reportPath = Join-Path $projectRoot 'Saved\Tests\Coast'
$shots = Join-Path $projectRoot 'Saved\Frames'
[void](New-Item -ItemType Directory -Force -Path $shots)
$testStart = Get-Date
$commands = '-ExecCmds=DisableAllScreenMessages,Automation RunTests AstraHip.'
& $ueCmd $projectFile /Game/Coast/Beach -game -unattended -RenderOffscreen -windowed -ResX=1440 -ResY=810 -ForceRes -NoSplash -nosound -nop4 -NoVSync -d3d12 -corelimit=6 @timing '-ini:Engine:[DevOptions.Shaders]:WorkerProcessPriority=0' $commands '-TestExit=Automation Test Queue Empty' "-ReportExportPath=$reportPath" "-abslog=$testLog" | Select-String -Pattern 'LogCoastFlesh|Test Completed|Error:|LogAutomationController: Warning|Tets |Pulse |Fatal error|Queue Empty'
if ($LASTEXITCODE -ne 0) { throw "UE test process returned $LASTEXITCODE. See $testLog" }
$report = Get-Item -LiteralPath "$reportPath\index.json"
if ($report.LastWriteTime -lt $testStart) { throw 'Report is stale.' }
$summary = Get-Content -LiteralPath $report.FullName -Raw | ConvertFrom-Json
$summary.tests | Select-Object fullTestPath,state,warnings,errors | Format-Table
if ($summary.failed -or $summary.notRun -or ($summary.succeeded + $summary.succeededWithWarnings -lt 2)) { throw "UE tests failed. See $testLog" }
foreach ($frameName in 'Side','Front','Stride','Squat','Dry','Wet','Oblique','Fit','FitStep','FitSquat','Rear','BodyFront','BodyRear','BodyAngle') {
    $frame = Get-Item -LiteralPath "$shots\$frameName.png"
    if ($frame.LastWriteTime -lt $testStart -or $frame.Length -lt 20000) { throw "Invalid render for $frameName" }
}
