# Native Windows build for Glossolalia.
# Requirements: Windows 10/11 x64, Visual Studio 2022 Build Tools (C++),
# Python 3.13 x64, Rust MSVC toolchain, Inno Setup 6 (optional).
$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    py -3.13 -m venv .venv
    & $Python -m pip install --upgrade pip
}
& $Python -m pip install --disable-pip-version-check -r requirements.txt -r requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw "Python dependency installation failed" }

$Version = (& $Python -c "import sys; sys.path.insert(0, 'src'); from glossolalia import APP_VERSION; print(APP_VERSION)").Trim()
if (-not $Version) { throw "Could not read APP_VERSION" }
Write-Host "Glossolalia version: $Version"

# Build the native bridge (Windows output is rsbridge.dll -> _rsbridge.pyd).
# Requires protoc on PATH or PROTOC pointed at protoc.exe.
Push-Location "vendor\rust"
cargo build --release -p rsbridge
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Rust build failed" }
Pop-Location
$Bridge = "vendor\rust\target\release\rsbridge.dll"
if (-not (Test-Path $Bridge)) { throw "rsbridge.dll not produced" }
Remove-Item "vendor\core\generated\anki\_rsbridge.so" -ErrorAction SilentlyContinue
Copy-Item $Bridge "vendor\core\generated\anki\_rsbridge.pyd" -Force

if (Test-Path "dist\windows") { Remove-Item -Recurse -Force "dist\windows" }
& $Python -m PyInstaller --noconfirm --clean `
    --distpath "dist\windows" --workpath "build\windows" `
    "packaging\windows\Glossolalia.spec"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$Dist = "dist\windows\Glossolalia"
if (-not (Test-Path "$Dist\Glossolalia.exe")) { throw "Glossolalia.exe missing" }

# Startup check with an isolated data directory.
$env:QT_QPA_PLATFORM = "offscreen"
$env:GLOSSOLALIA_BASE = Join-Path $env:TEMP "glossolalia-build-check"
& "$Dist\Glossolalia.exe" --startup-check
if ($LASTEXITCODE -ne 0) { throw "Startup check failed" }

$Portable = "dist\Glossolalia-Portable-$Version.zip"
if (Test-Path $Portable) { Remove-Item $Portable }
Compress-Archive -Path "$Dist\*" -DestinationPath $Portable -CompressionLevel Optimal

$Iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (Test-Path $Iscc) {
    & $Iscc "/DMyAppVersion=$Version" "/DSourceDir=$Root\$Dist" "packaging\windows\glossolalia.iss"
}
Get-FileHash $Portable -Algorithm SHA256 | Format-List
Write-Host "Build complete. Run the portable ZIP or installer on a clean Windows machine."
