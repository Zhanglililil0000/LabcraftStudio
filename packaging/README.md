# Windows Packaging Guide (Labcraft Studio)

Current version is stored in VERSION at the repository root. On Windows with Python 3.13 x64:

    py -3.13 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
    winget install JRSoftware.InnoSetup
    powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1

Use -SkipInstaller for only a portable archive. Use -Version x.y.z to override the default package filename version when doing local test builds.

- dist/LabcraftStudio/: standalone onedir bundle
- release/LabcraftStudio-win64-portable-x.y.z.zip: extract the full folder before running LabcraftStudio.exe
- release/LabcraftStudio-Setup-x.y.z.exe: per-user Inno Setup installer with file association
- labcraft/branding/logo.svg: shared original logo source
- generate_icon.py: multi-resolution 16–256 px ICO rendered from the SVG
- LabcraftStudio.spec: bundles locales, models, logo, version, license and Qt translations
- installer.iss: per-user Inno Setup 6 installer script

The packages are unsigned. For an offline smoke test, run the bundled LabcraftStudio.exe with --smoke-test and QT_QPA_PLATFORM=offscreen. It opens a blank window, verifies required resources and switches all themes; it never opens a user project.

## Automated release

The Windows release workflow runs on changes to VERSION on main, or on manual dispatch. It runs each regression test module in a separate process, except test_transition, which requires a trusted legacy checkout. It builds and smoke-tests the bundled executable, generates SHA256SUMS.txt, uploads artifacts, then creates the versioned GitHub release. Update VERSION and release-notes.md before a new release. Existing releases are not overwritten. Build output is ignored by Git.
