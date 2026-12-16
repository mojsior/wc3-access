param([switch]$Uninstall, [string]$GameDir = "C:\Program Files (x86)\Warcraft III")
# Installs WC3 Access's menu port helper (winmm.dll) next to BlizzardBrowser.exe. No game file is
# changed; one file is added. Everything else runs in "WC3 Access.exe", outside the game.
$ErrorActionPreference = 'Stop'
$dest = Join-Path $GameDir "_retail_\x86_64\BlizzardBrowser"
# Files the 0.1 DLL needed; 0.2 does its reading and speech in WC3 Access.exe.
$old = 'Tolk.dll', 'nvdaControllerClient64.dll', 'SAAPI64.dll', 'wc3access.js'
if (Get-Process 'Warcraft III' -ErrorAction SilentlyContinue) { throw "Close Warcraft III first." }
foreach ($f in $old) { $p = Join-Path $dest $f; if (Test-Path $p) { Remove-Item $p; "Removed old $f" } }
$dll = Join-Path $dest 'winmm.dll'
if ($Uninstall) {
    if (Test-Path $dll) { Remove-Item $dll; "Removed $dll" }
    return
}
# The release zip has winmm.dll beside this script; a source checkout has it in build\.
$src = Join-Path $PSScriptRoot 'winmm.dll'
if (-not (Test-Path $src)) { $src = Join-Path $PSScriptRoot 'build\winmm.dll' }
if (-not (Test-Path $dest)) { throw "Warcraft III is not in $GameDir. Run it again with your game folder: -GameDir 'D:\Games\Warcraft III'" }
Copy-Item $src $dll -Force
"Installed winmm.dll"
