# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for CV-Analyzer (Windows, single EXE).

Produces ``dist/CV-Analyzer.exe`` — one windowless file that runs without a
Python installation.

Run from the repository root::

    pyinstaller --noconfirm --clean packaging/cv-analyzer.spec

Requires a conda environment with the analyzer's dependencies (see
``packaging/README.md``).

Differences from a standard build:

* **pygmo** is shipped as a compiled module plus its DLL chain. conda's
  ``libblas`` stub loads the actual BLAS library only at runtime, so
  ``dllscan.py`` searches for it explicitly.
* **cmcrameri** ships its colour maps as files — without them matplotlib
  cannot find the colormaps.
* **pandastable** ships its plugins as files.
* A **runtime hook** redirects stdout/stderr to a log file, because the EXE
  has no console window.
"""

import os
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
# SPECPATH is the folder containing this spec file (packaging/), PKG the
# repository root above it.
PKG = Path(SPECPATH).resolve().parent          # repository root
ENV = Path(sys.prefix)                          # conda build environment
SP = ENV / "Lib" / "site-packages"
BIN = ENV / "Library" / "bin"

# dllscan.py sits next to this file
sys.path.insert(0, str(Path(SPECPATH).resolve()))
import dllscan  # noqa: E402  (path set above)

dllscan.pruefe_pefile()          # conda-DLLs


BUILD = PKG / "packaging" / ".build"
ICON = BUILD / "Icon.ico"

# ---------------------------------------------------------------------------
# Files that have to be present in the _MEIPASS folder at runtime
# ---------------------------------------------------------------------------
datas = [
    # The window icon: cv_analyzer/main.py looks it up via
    # pathlib.Path(__file__).parent / "Icon.png" — in the frozen state
    # that is <_MEIPASS>/cv_analyzer/Icon.png.
    (str(PKG / "cv_analyzer" / "Icon.png"), "cv_analyzer"),
    # Colour maps (60 .cmr files)
    (str(SP / "cmcrameri" / "cmaps"), "cmcrameri/cmaps"),
    # Plugins of the table view
    (str(SP / "pandastable" / "plugins"), "pandastable/plugins"),
]

# ---------------------------------------------------------------------------
# Compiled modules and their DLL chain
# ---------------------------------------------------------------------------
pygmo_core = sorted((SP / "pygmo").glob("core*.pyd"))
if not pygmo_core:
    raise SystemError(
        "pygmo not found in the build environment - the EXE would have no "
        "peak fit. Install it into the env (conda install -c conda-forge pygmo)."
    )


binaries = [(str(p), "pygmo") for p in pygmo_core]

# Starting points for the DLL analysis: everything that pulls in external DLLs.
startmodule = list(pygmo_core)
startmodule += sorted((SP / "numpy" / "linalg").glob("_umath_linalg*.pyd"))
startmodule += sorted((SP / "scipy" / "linalg").glob("_cython_lapack*.pyd"))
startmodule += sorted((SP / "scipy" / "linalg").glob("_fblas*.pyd"))
startmodule += sorted((SP / "PIL").glob("_imaging*.pyd"))

gefunden, fehlend = dllscan.sammle(startmodule, [ENV, BIN, SP])
binaries += [(str(p), ".") for p in gefunden]

if fehlend:
    print("Note: not found in the environment (provided by the system):")
    for name in fehlend:
        print("    %s" % name)

# ---------------------------------------------------------------------------
# Imports that PyInstaller cannot find statically
# ---------------------------------------------------------------------------
hiddenimports = [
    "pygmo.core",
    # matplotlib needs the Tk backend explicitly; in the frozen state it is
    # not selected automatically otherwise.
    "matplotlib.backends.backend_tkagg",
    "PIL.ImageTk",
    # numpy loads these sub-packages on first access ("from numpy import *"
    # resolves them via numpy.__all__). If one is missing, the import of
    # scipy already fails.
    "numpy.testing", "numpy.f2py", "numpy.linalg", "numpy.fft",
    "numpy.random", "numpy.ma", "numpy.char", "numpy.rec",
    "numpy.polynomial", "numpy.ctypeslib", "numpy.dtypes",
    "numpy.exceptions", "numpy.strings", "numpy.matlib",
    # scipy pulls these in via __getattr__ — not visible statically
    "scipy.cluster.hierarchy",
    "scipy.spatial.distance",
    "scipy.special",
    "scipy.signal",
    # projektdatei.py uses joblib directly
    "joblib.numpy_pickle",
    # openpyxl
    "openpyxl.cell._writer",
    "openpyxl.drawing.image",
]

# ---------------------------------------------------------------------------
# Leave out what only makes the EXE bigger
#
# Important: do NOT exclude anything from numpy. numpy resolves its
# sub-packages (numpy.testing, numpy.f2py, numpy.linalg, ...) lazily through
# numpy.__getattr__, but they are all listed in numpy.__all__ and are
# therefore triggered already by "from numpy import *". scipy does exactly
# that in scipy._external.array_api_compat and fails with
# ModuleNotFoundError if one of these packages is missing: even
# "from scipy import signal" breaks then.
# ---------------------------------------------------------------------------
excludes = [
    "PyQt5", "PyQt6", "PySide2", "PySide6", "wx",
    "IPython", "jupyter", "jupyter_client", "nbclient", "nbformat",
    "notebook", "tornado", "sphinx", "docutils",
    "pytest", "_pytest",
    "pandas.tests", "scipy.tests", "matplotlib.tests",
    "xmlrpc", "pydoc_data",
    "matplotlib.backends.backend_qt5agg", "matplotlib.backends.backend_qtagg",
    "matplotlib.backends.backend_webagg", "matplotlib.backends.backend_gtk3agg",
    "matplotlib.backends.backend_gtk4agg", "matplotlib.backends.backend_wx",
    "matplotlib.backends.backend_nbagg", "matplotlib.backends.backend_pdf",
    "matplotlib.backends.backend_pgf", "matplotlib.backends.backend_ps",
    "matplotlib.backends.backend_svg", "matplotlib.backends.backend_template",
]

a = Analysis(
    [str(PKG / "packaging" / "entrypoint.py")],
    pathex=[str(PKG)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[str(PKG / "packaging" / "rthook_stdio.py")],
    excludes=excludes,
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
    name="CV-Analyzer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,          # no console window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICON) if ICON.exists() else None,
    version=str(PKG / "packaging" / "version_info.txt"),
)
