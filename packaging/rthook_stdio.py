"""Runtime hook for the frozen EXE.

PyInstaller starts the EXE without a console window. In that case
``sys.stdout`` and ``sys.stderr`` are ``None`` — and any library that writes
to them (matplotlib, pandas, pygmo) raises ``AttributeError`` instead of
simply writing nothing.

This hook runs before the entry script and redirects both streams to a log
file in the user profile:

    %LOCALAPPDATA%\\CV-Analyzer\\cv-analyzer.log

In addition, the matplotlib backend is forced to "TkAgg". Without that,
matplotlib picks the "Agg" backend in a frozen application and the plot
window would stay empty.
"""

import os
import sys

# must be set before matplotlib is imported
os.environ["MPLBACKEND"] = "TkAgg"

_LOGDATEI = None


def _logpfad():
    global _LOGDATEI
    if _LOGDATEI is not None:
        return _LOGDATEI
    basis = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    ordner = os.path.join(basis, "CV-Analyzer")
    try:
        os.makedirs(ordner, exist_ok=True)
        _LOGDATEI = os.path.join(ordner, "cv-analyzer.log")
    except Exception:
        _LOGDATEI = os.devnull
    return _LOGDATEI


def _sichere_umleitung():
    for name in ("stdout", "stderr"):
        if getattr(sys, name, None) is not None:
            continue
        strom = None
        try:
            strom = open(_logpfad(), "a", encoding="utf-8", buffering=1)
        except Exception:
            try:
                strom = open(os.devnull, "w")
            except Exception:
                strom = None
        setattr(sys, name, strom)


_sichere_umleitung()
