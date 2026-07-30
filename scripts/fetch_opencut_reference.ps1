# Clona OpenCut classic (MIT) come riferimento locale — gitignored.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Dest = Join-Path $Root "third_party\opencut-classic"
$Url = if ($env:OPENCUT_CLASSIC_URL) { $env:OPENCUT_CLASSIC_URL } else { "https://github.com/OpenCut-app/opencut-classic.git" }
New-Item -ItemType Directory -Force -Path (Join-Path $Root "third_party") | Out-Null
if (Test-Path (Join-Path $Dest ".git")) {
  git -C $Dest fetch --depth 1 origin main
  git -C $Dest checkout -f FETCH_HEAD
  Write-Host "Updated $Dest"
} else {
  if (Test-Path $Dest) { Remove-Item -Recurse -Force $Dest }
  git clone --depth 1 $Url $Dest
  Write-Host "Cloned $Dest"
}
Write-Host "Vedi docs/decisions/0006-opencut-first-editor.md e docs/editor-tools.md"
