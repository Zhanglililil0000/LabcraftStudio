# Windows Packaging Guide (LabcraftStudio)

Build a standalone `--onedir` portable zip and (when Inno Setup 6 is installed) a double-click `Setup.exe` installer:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Version 0.1.0
```

Options:
- `-SkipInstaller`: only build `dist\LabcraftStudio\` and `release\LabcraftStudio-win64-portable-<Version>.zip`.
- To generate `release\LabcraftStudio-Setup-<Version>.exe`, install Inno Setup 6:
  ```powershell
  winget install JRSoftware.InnoSetup
  ```

Included scripts:
- `generate_icon.py`: generates multi-size `build\LabcraftStudio.ico` using PySide6 (no extra deps).
- `LabcraftStudio.spec`: PyInstaller `--onedir` spec bundling `locales`, `models`, and Qt translations.
- `installer.iss`: per-user Inno Setup 6 installer script with `.labcraft` file association.
- `build_windows.ps1`: one-click Windows PowerShell 5.1+ build script.
