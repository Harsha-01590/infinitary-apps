# Opens an existing WSL2 Ubuntu terminal. Does not install Windows features or run downloaded code.
param([string]$Distro = "Ubuntu-24.04")
$ErrorActionPreference = "Stop"
if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    throw "Install WSL2 first: see README.md and https://learn.microsoft.com/windows/wsl/install"
}
Write-Host "Windows uses Ubuntu WSL2 + WSLg, not the native Windows gateway."
Write-Host "Check that $Distro is version 2 in the following list:"
wsl.exe --list --verbose
if ($LASTEXITCODE -ne 0) { throw "WSL is not ready. Follow the README." }
Write-Host "If needed install/update WSL and Ubuntu as described in the README."
Write-Host "In Ubuntu, download/extract the kiro ZIP inside your Linux home and run:"
Write-Host "bash integrations/kiro/setup.sh --safe-display"
$answer = Read-Host "Open $Distro now? [y/N]"
if ($answer -match '^(y|yes)$') {
    wsl.exe --distribution $Distro --cd "~"
    if ($LASTEXITCODE -ne 0) { throw "Could not open Ubuntu. Check the distro name and WSL version." }
}
