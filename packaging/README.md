# Packaging: CV-Analyzer as a single Windows EXE

This folder contains everything needed for the PyInstaller build. The result
is **one** EXE file that runs without a Python installation.

```
packaging/
    build_windows.ps1     build script (checks, installs, builds)
    cv-analyzer.spec      PyInstaller specification
    entrypoint.py         entry point of the EXE (see below)
    rthook_stdio.py       runtime hook for stdout/stderr and the backend
    dllscan.py            finds the DLLs that have to be shipped
    make_icon.py          creates the .ico file for the EXE icon
    version_info.txt      version information shown in the Explorer
    README.md             this file
```

## 1. Create the build environment

Use a **separate** environment for the build only. Reason: under Windows,
conda ships numpy/scipy with Intel MKL — 549 MB of DLLs. A portable EXE
therefore uses OpenBLAS instead (27 MB). Your working environment
`cv-analyzer` stays untouched.

```powershell
conda create -n cv-analyzer-build -c conda-forge -y `
    python=3.12 `
    "libblas=*=*openblas" `
    numpy scipy pandas matplotlib openpyxl joblib cmcrameri pillow `
    pygmo pyinstaller tk

conda activate cv-analyzer-build
python -m pip install pandastable
```

`pandastable` is only available on PyPI, not on conda-forge.

## 2. Build

From the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
```

or manually:

```powershell
conda activate cv-analyzer-build
python -m pip install -e . --no-deps
python packaging\make_icon.py
python -m PyInstaller --noconfirm --clean packaging/cv-analyzer.spec
```

Result: `dist\CV-Analyzer.exe` (a single file).
`build/` and `dist/` are already listed in `.gitignore`.

> **Important:** the environment has to be *activated*. Without activation
> the DLLs from `Library\bin` are missing and the process dies on the first
> calculation (BLAS/LAPACK) with exit code `0xC06D007E` — without any
> message.

## 3. Verify

The EXE comes with a self-test:

```powershell
dist\CV-Analyzer.exe --selftest
```

It does the same as a manual session: import a measurement file, prepare it,
search peaks, fit peaks, save and load a project, integrate and export to
Excel. The report is written to `%LOCALAPPDATA%\CV-Analyzer\selftest.log`,
and the exit code is 0 on success.

Without an argument the self-test looks for the test file in
`Testdaten\palmsens-csv\` next to the EXE or in the working directory;
otherwise pass the path:

```powershell
dist\CV-Analyzer.exe --selftest "C:\path\to\measurement.csv"
```

## What the EXE can and cannot do

| | |
|---|---|
| Import, preparation, integration, peak fit, Excel export | complete, including pygmo |
| User interface | same as the Python version, German |
| Size | about 79 MB (one file) |
| Start-up time | about 10 s (the EXE extracts itself into a temporary folder on start) |
| Full self-test | about 15 s |
| Disk usage | about 79 MB, plus about 250 MB in the temporary folder while running |
| `.cvproj` files | written in the new format; read by version 2.0 |

The fit results of the EXE are identical to the Python version (down to the
last decimal — OpenBLAS instead of MKL).

Not included: the sample measurements from `Testdaten/`. For the self-test
the file has to be next to the EXE.

## Technical details

**`entrypoint.py`** — the entry point of the EXE instead of `CV_Analyzer.py`:

* `multiprocessing.freeze_support()` — the fit workers use the *spawn* start
  method on Windows. In a frozen EXE the child process starts the same EXE
  again; without this call the fit never runs.
* `MPLBACKEND=TkAgg` — inside a frozen application matplotlib otherwise
  picks the "Agg" backend and the plot window would stay empty.
* `--selftest` — see above.

**`rthook_stdio.py`** — the EXE has no console window, which means
`sys.stdout` and `sys.stderr` are `None`. Libraries that write to them
would raise `AttributeError` instead of silently writing nothing. The hook
redirects both streams to `%LOCALAPPDATA%\CV-Analyzer\cv-analyzer.log`.
It also pins the matplotlib backend to `TkAgg`.

**`dllscan.py`** — PyInstaller only finds dependent DLLs *next to* the file
it analyses. With conda they are collected in `Library\bin`. `dllscan.py`
reads the import table itself and searches there. On top of that there is
the special case of conda's `libblas.dll`: it is only a stub that loads the
actual BLAS library at runtime — that link does not appear in any import
table and is therefore added by hand.

**`cmcrameri`** ships its 60 colour maps as files, **pandastable** ships its
plugins as files. Without them matplotlib cannot find the colormaps and the
table extensions are missing.

## Pitfall: do not exclude numpy

The `excludes` list of the spec must **not** contain any numpy sub-package
(not even `numpy.testing` or `numpy.f2py`).

Reason: numpy resolves its sub-packages lazily on first access —
`numpy.linalg`, `numpy.testing`, `numpy.f2py` and others are listed in
`numpy.__all__` and are therefore resolved by `from numpy import *`. That is
exactly what scipy does in `scipy/_external/array_api_compat/_internal.py`:

```python
exec(f"from {mod.__name__} import *", objs)   # -> resolves numpy.testing & co.
```

If one of these packages is missing from the EXE, it is not the peak fit
that breaks but the import of scipy — and with it `from scipy import signal`
in `cv_analyzer/IO_Functions.py`:

```
ModuleNotFoundError: No module named 'numpy.testing'
```

That is why the affected numpy packages are additionally listed in the
spec's `hiddenimports`.
