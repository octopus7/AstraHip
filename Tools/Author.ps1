param([switch]$RebuildPosePanel, [switch]$MaterialsOnly, [switch]$MeshesOnly, [switch]$FollowerOnly, [switch]$SprayOnly, [switch]$RabbitOnly, [switch]$HorizonOnly, [switch]$WaterOnly, [switch]$BikiniOnly)
if ($BikiniOnly -and ($WaterOnly -or $HorizonOnly -or $RabbitOnly -or $SprayOnly -or $MaterialsOnly -or $MeshesOnly -or $FollowerOnly -or $RebuildPosePanel)) { throw 'Use -BikiniOnly by itself.' }
if ($WaterOnly -and ($HorizonOnly -or $RabbitOnly -or $SprayOnly -or $MaterialsOnly -or $MeshesOnly -or $FollowerOnly -or $RebuildPosePanel)) { throw 'Use -WaterOnly by itself.' }
if ($HorizonOnly -and ($RabbitOnly -or $SprayOnly -or $MaterialsOnly -or $MeshesOnly -or $FollowerOnly -or $RebuildPosePanel)) { throw 'Use -HorizonOnly by itself.' }
if ($RabbitOnly -and ($SprayOnly -or $MaterialsOnly -or $MeshesOnly -or $FollowerOnly -or $RebuildPosePanel)) { throw 'Use -RabbitOnly by itself.' }
if ($SprayOnly -and ($MaterialsOnly -or $MeshesOnly -or $FollowerOnly -or $RebuildPosePanel)) { throw 'Use -SprayOnly by itself to preserve the existing panel.' }
if ($FollowerOnly -and ($MaterialsOnly -or $MeshesOnly -or $RebuildPosePanel)) { throw 'Use -FollowerOnly by itself.' }
if ($MeshesOnly -and ($MaterialsOnly -or $RebuildPosePanel)) { throw '-MeshesOnly cannot rebuild materials or the panel.' }
. "$PSScriptRoot\Environment.ps1"
# This editor-only import consumes existing binaries. It never builds or deploys a platform.
$env:UE_SKIP_UBT_SDK_SETUP = '1'
$buildLog = Join-Path $logDir 'Author.log'
$authorArgs = @($projectFile, '-run=pythonscript', "-script=$PSScriptRoot\author.py", '-unattended', '-nullrhi', '-nop4', '-nosplash', '-nosound', '-NoAssetRegistryCache', "-abslog=$buildLog")
if ($RebuildPosePanel) { $authorArgs += '-RebuildPosePanel' }
if ($MaterialsOnly) { $authorArgs += '-CoastMaterialsOnly' }
if ($MeshesOnly) { $authorArgs += '-CoastMeshesOnly' }
if ($FollowerOnly) { $authorArgs += '-CoastFollowerOnly' }
if ($SprayOnly) { $authorArgs += '-CoastSprayOnly' }
if ($RabbitOnly) { $authorArgs += '-CoastRabbitOnly' }
if ($HorizonOnly) { $authorArgs += '-CoastHorizonOnly' }
if ($WaterOnly) { $authorArgs += '-CoastWaterOnly' }
if ($BikiniOnly) { $authorArgs += '-CoastBikiniOnly' }
& $ueCmd @authorArgs | Select-String -Pattern 'Error:|Warning:|executed successfully|COMPLETED|COAST_CONTENT_SAVED|Success -'
if ($LASTEXITCODE -ne 0 -or !(Select-String -LiteralPath $buildLog -SimpleMatch 'COAST_CONTENT_SAVED' -Quiet)) {
    throw "Content generation failed. See $buildLog"
}
