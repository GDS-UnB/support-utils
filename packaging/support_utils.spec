# -*- mode: python ; coding: utf-8 -*-
"""Spec reproduzivel do PyInstaller (--onedir) para a Central de Suporte GDS (UnB)."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files

SPEC_DIR = Path(SPECPATH).resolve()  # noqa: F821
REPO_ROOT = SPEC_DIR.parent
ENTRYPOINT = SPEC_DIR / "entrypoint.py"
SRC_DIR = REPO_ROOT / "src"

pyproject_text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
version_match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject_text, flags=re.MULTILINE)
APP_VERSION = version_match.group(1) if version_match else "0.0.0"

version_parts = [int(p) for p in re.findall(r"\d+", APP_VERSION)[:3]]
while len(version_parts) < 4:
    version_parts.append(0)
VERSION_TUPLE = tuple(version_parts[:4])

datas: list[tuple[str, str]] = [
    (str(REPO_ROOT / "configs"), "configs"),
]
binaries: list[tuple[str, str]] = []
hiddenimports: list[str] = [
    "support_utils.frozen",
    "support_utils.hub.presenters.workers",
    "openpyxl.cell._writer",
    "pdfminer.high_level",
    "tkinter",
    "tkinter.ttk",
    "tkinter.filedialog",
    "tkinter.messagebox",
    "tkinter.font",
]

for pkg_name in ("customtkinter", "pypdfium2", "pypdfium2_raw"):
    pkg_datas, pkg_bins, pkg_hidden = collect_all(pkg_name)
    datas.extend(pkg_datas)
    binaries.extend(pkg_bins)
    hiddenimports.extend(pkg_hidden)

datas.extend(collect_data_files("pdfminer"))

excludes = [
    "pytest",
    "_pytest",
    "ruff",
    "mypy",
    "pip_audit",
    "coverage",
    "matplotlib",
    "scipy",
    "IPython",
    "jupyter",
]

win_version_info = None
if sys.platform.startswith("win"):
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo,
        StringFileInfo,
        StringStruct,
        StringTable,
        VarFileInfo,
        VarStruct,
        VSVersionInfo,
    )

    win_version_info = VSVersionInfo(
        ffi=FixedFileInfo(
            filevers=VERSION_TUPLE,
            prodvers=VERSION_TUPLE,
            mask=0x3F,
            flags=0x0,
            OS=0x40004,
            fileType=0x1,
            subtype=0x0,
            date=(0, 0),
        ),
        kids=[
            StringFileInfo(
                [
                    StringTable(
                        "041604B0",
                        [
                            StringStruct("CompanyName", "Guardiões da Saúde (UnB)"),
                            StringStruct(
                                "FileDescription",
                                "Central de Suporte — Guardiões da Saúde (UnB)",
                            ),
                            StringStruct("FileVersion", APP_VERSION),
                            StringStruct("InternalName", "CentralSuporteGDS"),
                            StringStruct("OriginalFilename", "CentralSuporteGDS.exe"),
                            StringStruct("ProductName", "Central de Suporte GDS"),
                            StringStruct("ProductVersion", APP_VERSION),
                        ],
                    )
                ]
            ),
            VarFileInfo([VarStruct("Translation", [0x0416, 1200])]),
        ],
    )

a = Analysis(
    [str(ENTRYPOINT)],
    pathex=[str(SRC_DIR)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="CentralSuporteGDS",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    version=win_version_info,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="CentralSuporteGDS",
)
