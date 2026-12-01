@echo off
setlocal EnableExtensions
cd /d "%~dp0"

if /I "%~1"=="--help" goto :help
if /I "%~1"=="-h" goto :help
if not "%~1"=="" (
  echo [ERROR] Unknown option: %~1
  echo Run build.bat --help for usage.
  exit /b 2
)

echo.
echo [Glossolalia] Windows one-command build
echo Project: %CD%
echo.

where py >nul 2>&1
if errorlevel 1 (
  echo [ERROR] The Windows Python Launcher "py" was not found.
  echo Install Python 3.13 x64 from https://www.python.org/downloads/windows/
  echo and make sure "py" is on PATH.
  exit /b 1
)

py -3.13 --version >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Python 3.13 is required but "py -3.13" failed.
  echo Install Python 3.13 x64, then re-run build.bat.
  exit /b 1
)

where powershell >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Windows PowerShell was not found.
  exit /b 1
)

where cargo >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Rust/Cargo was not found.
  echo Install the Rust MSVC toolchain from https://rustup.rs/ and re-run.
  exit /b 1
)

if defined PROTOC (
  if not exist "%PROTOC%" (
    echo [ERROR] PROTOC is set but the file does not exist: "%PROTOC%"
    exit /b 1
  )
) else (
  where protoc >nul 2>&1
  if errorlevel 1 (
    echo [ERROR] protoc was not found.
    echo Install Protocol Buffers and add protoc.exe to PATH, or set PROTOC to its path.
    echo Download: https://github.com/protocolbuffers/protobuf/releases
    exit /b 1
  )
)

if not exist "packaging\windows\build_windows.ps1" (
  echo [ERROR] packaging\windows\build_windows.ps1 is missing.
  exit /b 1
)

echo [1/3] Preparing .venv and Python dependencies...
echo [2/3] Building native bridge and PyInstaller bundle...
echo [3/3] Creating portable ZIP / installer...
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0packaging\windows\build_windows.ps1"
if errorlevel 1 (
  echo.
  echo [ERROR] Windows build failed. Read the PowerShell error above.
  echo Check Python 3.13, Rust MSVC, protoc, and network access to PyPI.
  exit /b 1
)

echo.
echo [OK] Build complete.
echo Artifacts:
echo   dist\windows\Glossolalia\
echo   dist\Glossolalia-Portable-*.zip
echo   dist\Glossolalia-Setup-1.0.0.exe  (only if Inno Setup 6 is installed)
echo.
echo Install the portable ZIP or run the Setup EXE on a clean Windows machine.
exit /b 0

:help
echo Glossolalia Windows build
echo.
echo Usage:
echo   build.bat
echo   build.bat --help
echo.
echo Requires: Windows 10/11 x64, Python 3.13, Rust MSVC, protoc,
echo           Inno Setup 6 (optional installer), network for pip/cargo.
echo Output: dist\windows\, dist\Glossolalia-Portable-*.zip
echo.
echo The script creates/reuses .venv, installs requirements, builds the native
echo bridge, runs PyInstaller, and performs a --startup-check startup check.
exit /b 0
