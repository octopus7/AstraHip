$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$projectFile = Join-Path $projectRoot 'AstraHip.uproject'
$engineCandidates = @($env:UE58_ROOT, 'C:\Program Files\Epic Games\UE_5.8', 'E:\WorkTemp\Epic Games\UE_5.8')
$ueRoot = $engineCandidates | Where-Object { $_ -and (Test-Path -LiteralPath (Join-Path $_ 'Engine\Binaries\Win64\UnrealEditor.exe')) } | Select-Object -First 1
if (!$ueRoot) { throw 'Set UE58_ROOT to the folder containing Engine in your UE 5.8 installation.' }
$ueEngine = Join-Path $ueRoot 'Engine'
$ueCmd = Join-Path $ueEngine 'Binaries\Win64\UnrealEditor-Cmd.exe'
$ueEditor = Join-Path $ueEngine 'Binaries\Win64\UnrealEditor.exe'
$logDir = Join-Path $projectRoot 'Saved\Logs'
[void](New-Item -ItemType Directory -Force -Path $logDir)
