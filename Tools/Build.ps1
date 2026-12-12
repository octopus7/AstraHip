. "$PSScriptRoot\Environment.ps1"
$dotnetExe = Get-ChildItem -Path "$ueEngine\Binaries\ThirdParty\DotNet\*\win-x64\dotnet.exe" | Sort-Object FullName -Descending | Select-Object -First 1
if (!$dotnetExe) { throw 'Engine bundled .NET runtime not found.' }
& $dotnetExe.FullName "$ueEngine\Binaries\DotNET\UnrealBuildTool\UnrealBuildTool.dll" AstraHipEditor Win64 Development "-Project=$projectFile" -WaitMutex -NoHotReloadFromIDE -NoUBA -MaxParallelActions=8 "-Log=$logDir\Build.log"
if ($LASTEXITCODE -ne 0) { throw "UnrealBuildTool failed ($LASTEXITCODE)" }
