# Builds the desktop app into native\out\app
$env:DOTNET_CLI_TELEMETRY_OPTOUT = 1
$env:Path = "C:\Program Files\dotnet;C:\Program Files (x86)\Microsoft Visual Studio\Installer;$env:Path"
Set-Location $PSScriptRoot
dotnet publish -c Release -o ..\out\app --nologo -v q
