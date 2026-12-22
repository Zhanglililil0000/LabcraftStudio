# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PySide6.QtCore import QLibraryInfo

ROOT = Path(SPECPATH).resolve().parent
ICON_PATH = ROOT / "build" / "LabcraftStudio.ico"

datas = [
    (str(ROOT / "labcraft" / "locales"), "labcraft/locales"),
    (str(ROOT / "labcraft" / "models"), "labcraft/models"),
    (str(ROOT / "labcraft" / "branding"), "labcraft/branding"),
    (str(ROOT / "VERSION"), "."),
    (str(ROOT / "LICENSE"), "."),
]

zh_qm = Path(QLibraryInfo.path(QLibraryInfo.TranslationsPath)) / "qtbase_zh_CN.qm"
if zh_qm.is_file():
    datas.append((str(zh_qm), "PySide6/translations"))

hiddenimports = [
    "pyqtgraph",
    "numpy",
    "matplotlib",
    "matplotlib.backends.backend_qtagg",
    "matplotlib.backends.backend_agg",
    "PySide6.QtSvg",
    "PySide6.QtSvgWidgets",
]

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "PyQt5", "PyQt6"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LabcraftStudio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ICON_PATH) if ICON_PATH.is_file() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="LabcraftStudio",
)
