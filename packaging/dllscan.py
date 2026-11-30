"""Collect the DLLs that a frozen EXE has to ship with.

PyInstaller resolves the dependencies of a DLL through its import table and
looks for the dependent DLLs *next to* the analysed file. With conda
installations the DLLs are not stored next to the Python module, however,
but collected in ``Library\\bin``:

    envs\\cv-analyzer-build\\Library\\bin\\pagmo.dll

This module therefore evaluates the import table itself and searches the
conda directories for the matching files.

There is one more special case with conda: ``libblas.dll`` is only a stub
that loads the actual BLAS library at runtime (OpenBLAS or MKL). That link
is not visible in any import table — it has to be added by hand (see
``EXTRA_DLL_MUSTER``).
"""

import os
from pathlib import Path

try:
    import pefile
except ImportError:  # pragma: no cover - diagnostics only
    pefile = None


# DLLs that Windows itself provides. They do not need to be shipped.
SYSTEM_DLL = frozenset((
    "kernel32.dll", "user32.dll", "gdi32.dll", "advapi32.dll", "shell32.dll",
    "ole32.dll", "oleaut32.dll", "comctl32.dll", "comdlg32.dll", "ws2_32.dll",
    "wsock32.dll", "imm32.dll", "setupapi.dll", "crypt32.dll", "winspool.drv",
    "msvcrt.dll", "ntdll.dll", "psapi.dll", "iphlpapi.dll", "winmm.dll",
    "wldap32.dll", "secur32.dll", "netapi32.dll", "userenv.dll", "version.dll",
    "mpr.dll", "shlwapi.dll", "uxtheme.dll", "dwmapi.dll",
    "dbghelp.dll", "winhttp.dll", "dnsapi.dll", "powrprof.dll",
    "mswsock.dll", "normaliz.dll", "combase.dll", "difxapi.dll", "clbcatq.dll",
    "wintrust.dll", "imagehlp.dll", "cfgmgr32.dll", "bcrypt.dll", "ncrypt.dll",
    "rpcrt4.dll", "wtsapi32.dll", "wevtapi.dll",
))

# The UCRT (Universal C Runtime) is part of Windows 10/11.
UCRT_DLL = frozenset((
    "api-ms-win-crt-heap-l1-1-0.dll", "api-ms-win-crt-math-l1-1-0.dll",
    "api-ms-win-crt-runtime-l1-1-0.dll", "api-ms-win-crt-string-l1-1-0.dll",
    "api-ms-win-crt-convert-l1-1-0.dll", "api-ms-win-crt-environment-l1-1-0.dll",
    "api-ms-win-crt-stdio-l1-1-0.dll", "api-ms-win-crt-time-l1-1-0.dll",
    "api-ms-win-crt-locale-l1-1-0.dll", "api-ms-win-crt-multibyte-l1-1-0.dll",
    "api-ms-win-crt-filesystem-l1-1-0.dll", "api-ms-win-crt-process-l1-1-0.dll",
    "api-ms-win-crt-utility-l1-1-0.dll", "api-ms-win-crt-private-l1-1-0.dll",
    "api-ms-win-core-synch-l1-1-0.dll", "api-ms-win-core-profile-l1-1-0.dll",
    "api-ms-win-core-console-l1-1-0.dll", "api-ms-win-core-fibers-l1-1-0.dll",
    "api-ms-win-core-heap-l1-1-0.dll", "api-ms-win-core-libraryloader-l1-1-0.dll",
    "api-ms-win-core-memory-l1-1-0.dll", "api-ms-win-core-namedpipe-l1-1-0.dll",
    "api-ms-win-core-string-l1-1-0.dll", "api-ms-win-core-sysinfo-l1-1-0.dll",
    "api-ms-win-core-timezone-l1-1-0.dll", "api-ms-win-core-util-l1-1-0.dll",
    "api-ms-win-core-interlocked-l1-1-0.dll", "api-ms-win-core-localization-l1-1-0.dll",
    "api-ms-win-core-rtlsupport-l1-1-0.dll", "api-ms-win-core-processthreads-l1-1-0.dll",
    "api-ms-win-downlevel-kernel32-l1-1-0.dll",
    "ext-ms-win-downlevel-kernel32-l1-1-0.dll",
))

# DLLs shipped with Python itself or required by the interpreter.
INTERPRETER_DLL = frozenset((
    "python3.dll", "python311.dll", "python312.dll", "python313.dll",
    "vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll",
    "vcomp140.dll", "ucrtbase.dll",
))

# Patterns for DLLs that conda loads at runtime and that therefore do not
# show up in any import table.
EXTRA_DLL_MUSTER = (
    # conda ships "libblas.dll" only as a stub that loads the actual BLAS
    # library at runtime. In the OpenBLAS build this is "openblas.dll"
    # (27 MB); in the MKL build it would be the "mkl_*.dll" files.
    "*openblas*.dll",
    "libblas.dll",
    "libcblas.dll",
    "liblapack.dll",
    "libgfortran*.dll",
    "mkl_rt*.dll",
    "mkl_core*.dll",
    "tbb12.dll",
)


def _importe(pfad):
    """Return the DLL names from the import table of a PE file."""
    if pefile is None:
        return []
    try:
        pe = pefile.PE(str(pfad), fast_load=True)
        pe.parse_data_directories(
            directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
        return sorted({e.dll.decode().lower() for e in pe.DIRECTORY_ENTRY_IMPORT})
    except Exception:
        return []


def _finde(name, suchpfade):
    for ordner in suchpfade:
        kandidat = ordner / name
        if kandidat.exists():
            return kandidat
    return None


def sammle(startmodule, suchpfade, extra_muster=EXTRA_DLL_MUSTER):
    """Collect every DLL that is needed by ``startmodule``.

    :param startmodule: files whose import table is read.
    :param suchpfade: directories searched for the DLLs.
    :param extra_muster: additional patterns for DLLs loaded at runtime.
    :return: (found, missing) — lists with full paths and DLL names.
    """
    suchpfade = [Path(p) for p in suchpfade]

    # DLLs that conda only loads at runtime (they appear in no import table).
    # They are start points of the walk as well: openblas.dll itself depends
    # on libgcc_s_seh-1.dll, libwinpthread-1.dll and libquadmath-0.dll, and
    # those are invisible unless its own import table is read.
    zusatz = []
    for muster in extra_muster:
        for ordner in suchpfade:
            if not ordner.is_dir():
                continue
            for treffer in sorted(ordner.glob(muster)):
                if treffer.is_file():
                    zusatz.append(treffer)

    gefunden, fehlend = [], []
    gesehen = set()
    stapel = list(startmodule) + zusatz

    while stapel:
        aktuell = stapel.pop()
        for name in _importe(aktuell):
            if name in gesehen:
                continue
            gesehen.add(name)
            if name in SYSTEM_DLL or name in UCRT_DLL or name in INTERPRETER_DLL:
                continue
            treffer = _finde(name, suchpfade)
            if treffer is not None:
                gefunden.append(treffer)
                stapel.append(treffer)
            else:
                fehlend.append(name)

    # drop duplicates, keep the order
    schluessel_gesehen = set()
    ohne_doppelte = []
    for eintrag in zusatz + gefunden:
        schluessel = str(eintrag).lower()
        if schluessel not in schluessel_gesehen:
            schluessel_gesehen.add(schluessel)
            ohne_doppelte.append(eintrag)

    return ohne_doppelte, sorted(set(fehlend))


def pruefe_pefile():
    """Abort the build if the import-table reader is not available.

    Without pefile ``_importe()`` silently returns nothing, the build stays
    green and the EXE dies on the first BLAS call with 0xC06D007E.
    """
    if pefile is None:
        raise SystemError(
            "pefile is missing in the build environment. Without the import "
            "table the conda DLLs are not shipped and the EXE crashes on the "
            "first BLAS call. Install it with:  python -m pip install pefile"
        )
