# Run from Windows after Ubuntu 24.04 is installed in WSL2.
# Installs gem5's build packages, then builds and smoke-tests gem5.
param(
    [string]$Distro = "Ubuntu-24.04"
)

$ErrorActionPreference = "Stop"
$env:WSL_UTF8 = "1"

$repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if ($repo -notmatch "^([A-Za-z]):\\(.*)$") {
    throw "Repo path is not on a Windows drive letter: $repo"
}
$drive = $Matches[1].ToLower()
$rest = ($Matches[2] -replace "\\", "/")
$wslRepo = "/mnt/$drive/$rest"

$wsl = Get-Command wsl.exe -ErrorAction SilentlyContinue
if (-not $wsl) {
    throw "WSL is not installed. In an Administrator PowerShell run: wsl --install -d Ubuntu-24.04  then reboot."
}

$names = & wsl.exe -l -q 2>&1 | Out-String
if ($LASTEXITCODE -ne 0) {
    throw "WSL is installed but not usable yet. Reboot if Windows asked you to, then run this script again.`n$names"
}
if ($names -notmatch [regex]::Escape($Distro)) {
    throw "Distro '$Distro' is not installed. Run: wsl --install -d $Distro"
}

Write-Host "Using $Distro to set up gem5 from $wslRepo"
& wsl.exe -d $Distro -e bash -lc "cd '$wslRepo' && bash scripts/install-deps.sh && bash scripts/build-and-test.sh"
if ($LASTEXITCODE -ne 0) {
    throw "gem5 setup failed inside $Distro (exit $LASTEXITCODE)."
}
