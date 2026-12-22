# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_data_files

ROOT = Path(SPECPATH).resolve()
datas = []
binaries = []
hiddenimports = [
    "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
    "cv2", "numpy", "scipy", "soundfile", "psutil",
    "onnxruntime", "torch", "torchaudio", "df", "libdf",
    "imageio_ffmpeg",
]

# Dynamic modules and native DLLs used by the optional audio AI and ONNX runtimes.
for package in ("PySide6", "onnxruntime", "torch", "torchaudio", "df", "libdf", "soundfile", "imageio_ffmpeg"):
    try:
        package_datas, package_binaries, package_hidden = collect_all(package)
        datas += package_datas
        binaries += package_binaries
        hiddenimports += package_hidden
    except (ImportError, ModuleNotFoundError):
        pass

models_dir = ROOT / "models"
if models_dir.exists():
    datas.append((str(models_dir), "models"))

a = Analysis(
    [str(ROOT / "src" / "nova" / "app.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=sorted(set(hiddenimports)),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "IPython", "notebook", "tkinter"],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="NOVA_AI_RESTORATION",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch="x86_64",
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="NOVA_AI_RESTORATION",
)
