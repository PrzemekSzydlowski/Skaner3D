# Skaner3D - pobiera i rozpakowuje COLMAP i OpenMVS do folderu narzedzia
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$tu = Split-Path -Parent $MyInvocation.MyCommand.Path
$narz = Join-Path $tu "narzedzia"
New-Item -ItemType Directory -Force -Path $narz | Out-Null

$pliki = @(
  @{ nazwa = "COLMAP";  url = "https://github.com/colmap/colmap/releases/download/4.2.1/colmap-x64-windows-nocuda.zip"; cel = "COLMAP" },
  @{ nazwa = "OpenMVS"; url = "https://github.com/cdcseacave/openMVS/releases/download/v2.4.0/OpenMVS_Windows_x64.zip"; cel = "OpenMVS" }
)

foreach ($p in $pliki) {
  $zip = Join-Path $narz ($p.cel + ".zip")
  $dok = Join-Path $narz $p.cel
  if (Test-Path $dok) { Write-Host "$($p.nazwa): juz jest ($dok)"; continue }
  Write-Host "Pobieram $($p.nazwa)..."
  Invoke-WebRequest -Uri $p.url -OutFile $zip -UseBasicParsing
  Write-Host "Rozpakowuje $($p.nazwa)..."
  Expand-Archive -Path $zip -DestinationPath $dok -Force
  Remove-Item $zip
}

Write-Host ""
$colmap = Get-ChildItem -Path $narz -Recurse -Filter "colmap.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
$mvs = Get-ChildItem -Path $narz -Recurse -Filter "DensifyPointCloud.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
Write-Host ("colmap.exe:            " + $(if ($colmap) { $colmap.FullName } else { "NIE ZNALEZIONO" }))
Write-Host ("DensifyPointCloud.exe: " + $(if ($mvs) { $mvs.FullName } else { "NIE ZNALEZIONO" }))

$py = $null
try { $py = (& py -3 --version) 2>&1 } catch {}
if (-not $py) { try { $py = (& python --version) 2>&1 } catch {} }
Write-Host ("Python:                " + $(if ($py) { $py } else { "BRAK" }))
Write-Host ""
Write-Host "SKANER3D_INSTALACJA_KONIEC"
