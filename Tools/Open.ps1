param([switch]$Demo)
. "$PSScriptRoot\Environment.ps1"
if (!(Test-Path -LiteralPath "$projectRoot\Binaries\Win64\UnrealEditor-AstraHip.dll")) { & "$PSScriptRoot\Build.ps1" }
if (!(Test-Path -LiteralPath "$projectRoot\Content\Coast\Beach.umap")) { & "$PSScriptRoot\Author.ps1" }
$launchArgs = @($projectFile, '/Game/Coast/Beach', '-nosplash')
if ($Demo) { $launchArgs += @('-game','-windowed','-ResX=1600','-ResY=900') }
& $ueEditor @launchArgs
