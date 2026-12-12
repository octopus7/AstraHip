# Record sequenced, lossless UE frames, then encode only this run at a fixed cadence.
param([ValidateSet('CondensedMilk','Pressure','Ears','YellowFruitJuice','FourPours')][string]$Study='CondensedMilk',[switch]$Preview)
if ($Preview -and $Study -eq 'CondensedMilk') { throw 'No preview for the milk recording.' }
. "$PSScriptRoot\Environment.ps1"
$env:UE_SKIP_UBT_SDK_SETUP = '1'
$encoder = (Get-Command ffmpeg -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
$probe = (Get-Command ffprobe -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
$sequence = @{ CondensedMilk='Milk'; Pressure='Press'; Ears='Ear'; YellowFruitJuice='Juice'; FourPours='Pour' }[$Study]
$frames = Join-Path $projectRoot "Saved\${sequence}Frames"
if ($Preview) { $frames = Join-Path $projectRoot "Saved\Preview\${sequence}Frames" }
$count = if ($Study -eq 'Ears') { 150 } elseif ($Study -eq 'FourPours') { 360 } else { 270 }
$prefix = if ($sequence -in 'Milk','Juice','Pour') { $sequence } else { 'Frame' }
$reportName = if ($Study -eq 'CondensedMilk') { 'Capture' } elseif ($Preview) { "Preview$Study" } else { "Capture$Study" }
$videoDir = Join-Path $projectRoot 'Saved\Films'
[void](New-Item -ItemType Directory -Force -Path $frames,$videoDir)
$testLog = Join-Path $logDir "$reportName.log"
$reportPath = Join-Path $projectRoot "Saved\Tests\$reportName"
$output = Join-Path $videoDir "$Study.mp4"
$begin = Get-Date
$arguments = @($projectFile,'/Game/Coast/Beach','-game','-unattended','-RenderOffscreen','-windowed',
    '-ResX=1920','-ResY=1080','-ForceRes','-NoSplash','-nosound','-nop4','-NoVSync','-d3d12','-corelimit=6',
    '-UseFixedTimeStep','-FPS=30','-ini:Engine:[/Script/Engine.AutomationTestSettings]:DefaultInteractiveFramerate=1',
    "-ExecCmds=DisableAllScreenMessages,Automation RunTests Capture.Tideline.$Study",
    '-TestExit=Automation Test Queue Empty',"-ReportExportPath=$reportPath","-abslog=$testLog")
if ($Preview) { $arguments += '-CoastPreview' }
& $ueCmd @arguments | Select-String -Pattern 'Error:|Fatal error|Test Completed|Milk capture:|Juice capture:|Pour \d|Press .* peak'
if ($LASTEXITCODE -ne 0) { throw "Capture ended with $LASTEXITCODE" }
$report = Get-Item -LiteralPath "$reportPath\index.json"
$summary = Get-Content -LiteralPath $report.FullName -Raw | ConvertFrom-Json
if ($report.LastWriteTime -lt $begin -or $summary.failed -or ($summary.succeeded + $summary.succeededWithWarnings -ne 1)) { throw 'Capture failed' }
if ($prefix -eq 'Frame') {
    $data = Get-Item -LiteralPath (Join-Path $frames 'Motion.csv')
    if ($data.LastWriteTime -lt $begin -or (Import-Csv -LiteralPath $data.FullName).Count -ne $count) { throw 'Missing motion samples' }
}
foreach ($i in 0..($count-1)) {
    if ($Preview -and ($i % 90) -notin 8,21,34,56,67,84) { continue }
    $frame = Get-Item -LiteralPath (Join-Path $frames ("${prefix}_{0:0000}.png" -f $i))
    if ($frame.LastWriteTime -lt $begin -or $frame.Length -lt 20000) { throw "Missing frame $i" }
}
if ($Preview) { return }
& $encoder -hide_banner -loglevel error -y -framerate 30 -start_number 0 -i "$frames\${prefix}_%04d.png" -frames:v $count -an -c:v libx264 -threads 6 -preset medium -crf 16 -pix_fmt yuv420p -movflags +faststart $output
if ($LASTEXITCODE) { throw 'Video encoding failed' }
$info = & $probe -v error -select_streams v:0 -count_frames -show_entries stream=codec_name,width,height,avg_frame_rate,nb_read_frames,duration -of json $output | ConvertFrom-Json
$track = $info.streams[0]
if ($track.width -ne 1920 -or $track.height -ne 1080 -or $track.nb_read_frames -ne $count -or $track.avg_frame_rate -ne '30/1') { throw 'Invalid recording' }
$track | Format-List
Get-Item -LiteralPath $output | Select-Object FullName,Length
