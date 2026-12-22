param(
    [string]$Version = "",
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$AppName = "LabcraftStudio"
if (-not $Version) { $Version = (Get-Content (Join-Path $RepoRoot "VERSION") -Raw).Trim() }
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw "Invalid version: $Version" }

if (-not (Test-Path $Python)) {
    throw "Virtual environment Python not found at $Python"
}

Push-Location $RepoRoot
try {
    $hasPyInstaller = (& $Python -c "import importlib.util; print('1' if importlib.util.find_spec('PyInstaller') else '0')").Trim()
    if ($hasPyInstaller -ne "1") {
        Write-Host "[LabcraftStudio] Installing PyInstaller into .venv..."
        if (Get-Command uv -ErrorAction SilentlyContinue) {
            & uv pip install --python $Python pyinstaller
        } else {
            & $Python -m pip install pyinstaller
        }
        if ($LASTEXITCODE -ne 0) { throw "Failed to install PyInstaller" }
    }

    Write-Host "[LabcraftStudio] Generating application icon..."
    & $Python (Join-Path $PSScriptRoot "generate_icon.py") (Join-Path $RepoRoot "build\$AppName.ico")
    if ($LASTEXITCODE -ne 0) { throw "Icon generation failed" }

    Write-Host "[LabcraftStudio] Building PyInstaller onedir bundle..."
    & $Python -m PyInstaller (Join-Path $PSScriptRoot "$AppName.spec") --noconfirm --clean
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed" }

    $ReleaseDir = Join-Path $RepoRoot "release"
    New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null
    $ZipPath = Join-Path $ReleaseDir "$AppName-win64-portable-$Version.zip"
    if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
    Write-Host "[LabcraftStudio] Creating portable archive $ZipPath..."
    # Zip the whole onedir distribution including PyInstaller runtime libraries.
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::CreateFromDirectory((Join-Path $RepoRoot "dist\$AppName"), $ZipPath, [System.IO.Compression.CompressionLevel]::Optimal, $true)

    if (-not $SkipInstaller) {
        $Iscc = $null
        $cmd = Get-Command iscc -ErrorAction SilentlyContinue
        if ($cmd) {
            $Iscc = $cmd.Source
        } else {
            $candidates = @(
                "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
                "C:\Program Files\Inno Setup 6\ISCC.exe",
                (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
            )
            $Iscc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
        }
        if ($Iscc) {
            Write-Host "[LabcraftStudio] Compiling Inno Setup installer..."
            & $Iscc "/DAppVersion=$Version" (Join-Path $PSScriptRoot "installer.iss")
            if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed" }
        } else {
            Write-Host "[LabcraftStudio] Inno Setup (ISCC.exe) not found; skipped Setup.exe."
            Write-Host "  Install via: winget install JRSoftware.InnoSetup"
            Write-Host "  Portable zip is ready at: $ZipPath"
        }
    }

    Write-Host "[LabcraftStudio] Done. Artifacts in: $ReleaseDir"
} finally {
    Pop-Location
}
