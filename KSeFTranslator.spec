# -*- mode: python ; coding: utf-8 -*-

import os
from pathlib import Path
import sys

from PyInstaller.utils.hooks import collect_all, collect_submodules


# Ignore stale machine-level Tcl/Tk paths and use the libraries bundled with
# the Python installation that runs PyInstaller.
tcl_root = Path(sys.base_prefix) / "tcl"
for env_name, pattern in (("TCL_LIBRARY", "tcl8.*"), ("TK_LIBRARY", "tk8.*")):
    candidates = sorted(path for path in tcl_root.glob(pattern) if path.is_dir())
    if candidates:
        os.environ[env_name] = str(candidates[-1])


hiddenimports = collect_submodules("src.ksef_translator")
oracledb_datas, oracledb_binaries, oracledb_hiddenimports = collect_all("oracledb")
hiddenimports += oracledb_hiddenimports
hiddenimports += ["getpass"]


binaries = []
binaries += oracledb_binaries

datas = [
    ("oracle_enrichment.example.ini", "."),
    ("oracle_recipient_lookup.example.sql", "."),
    ("README.md", "."),
    ("docs", "docs"),
]
datas += oracledb_datas


a = Analysis(
    ["run_gui.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="KSeFTranslator",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
