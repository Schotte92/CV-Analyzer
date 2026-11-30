"""Entry point of the frozen application (PyInstaller).

This is the file PyInstaller uses as the starting point of the EXE.
It does three things that a plain ``python CV_Analyzer.py`` does not need:

1. ``multiprocessing.freeze_support()`` — the fit workers use the *spawn*
   start method on Windows. In a frozen EXE the child process starts the
   same EXE again; without this call the fit never starts (or the child
   boots the GUI a second time).
2. ``MPLBACKEND=TkAgg`` — inside a frozen application matplotlib otherwise
   picks the "Agg" backend, and the plot window would stay empty.
3. ``--selftest`` — verifies the built EXE without user interaction. The
   self-test writes its report to
   ``%LOCALAPPDATA%\\CV-Analyzer\\selftest.log`` and exits with code 0
   (everything fine) or 1 (failure).
"""

import multiprocessing
import os
import sys


def _starten():
    """Start the GUI (after the prerequisites have been set up)."""
    # Tkinter has to be imported before matplotlib, otherwise matplotlib
    # does not find the "TkAgg" backend.
    os.environ.setdefault("MPLBACKEND", "TkAgg")

    from cv_analyzer.main import run
    run()


def _selftest(pfad):
    """Check the frozen EXE: import -> fit -> save/load.

    :param pfad: measurement file for the test (PalmSens CSV). If None,
                 Testdaten/palmsens-csv is searched.
    :return: True if the test succeeded.
    """
    import queue
    import time
    import traceback

    import numpy as np
    import tkinter as tk
    from tkinter import simpledialog

    # The channel dialog is not needed in the self-test.
    simpledialog.askstring = lambda *a, **k: "all"

    from cv_analyzer import IO_Functions, projektdatei
    from cv_analyzer.curve import Curve
    from cv_analyzer.main import ThreadedClient

    bericht = []
    ok = False
    root = None
    try:
        if pfad is None or not os.path.isfile(pfad):
            basis = os.path.dirname(os.path.abspath(sys.executable))
            kandidaten = [
                os.path.join(basis, "Testdaten", "palmsens-csv",
                             "Gold-AgCl-Pt-0.5M-H2SO4-0.5Vps.csv"),
                os.path.join(os.getcwd(), "Testdaten", "palmsens-csv",
                             "Gold-AgCl-Pt-0.5M-H2SO4-0.5Vps.csv"),
            ]
            for kandidat in kandidaten:
                if os.path.isfile(kandidat):
                    pfad = kandidat
                    break
            else:
                raise FileNotFoundError(
                    "No test file found — please pass the path as an argument.")

        bericht.append("Python      : %s" % sys.version.split()[0])
        bericht.append("Executable  : %s" % sys.executable)
        bericht.append("frozen      : %s" % getattr(sys, "frozen", False))
        bericht.append("Test file   : %s" % pfad)

        root = tk.Tk()
        client = ThreadedClient(root)
        gui = client.gui

        daten = IO_Functions.Import_PalmSensCSV(pfad)
        for i in range(len(daten["Channels"])):
            c = Curve()
            c.id = gui.Settings["CurveID_Iterator"].get()
            gui.Settings["CurveID_Iterator"].set(c.id + 1)
            c.name = os.path.basename(pfad)
            c.electrode = ""
            c.channel = daten["Channels"][i]
            c.cycle = daten["Cycles"][i]
            c.vRate = daten["vRate"]
            c.raw_data = {"t": daten["tn"][i], "E": daten["En"][i], "I": daten["In"][i],
                          "E_rev": daten["En_rev"][i], "dt": daten["dt"], "dE": daten["dE"]}
            c.active = True
            gui.Data.append(c)
        bericht.append("Import      : %d curves" % len(gui.Data))

        gui.Settings["SavGol_Active"].set(1)
        gui.Settings["SavGol_Width"].set(0.05)
        gui.Recalculate()
        bericht.append("Preparation : OK (Savitzky-Golay)")

        gui.Settings["Fit_ERangeStart_Forward"].set(0.05)
        gui.Settings["Fit_ERangeEnd_Forward"].set(0.45)
        gui.Settings["Fit_ERangeStart_Reverse"].set(0.0)
        gui.Settings["Fit_ERangeEnd_Reverse"].set(0.0)
        gui.SearchPeaks()
        kandidaten = gui.GetPeakCandidates()["E1 / V"]
        bericht.append("Peak search : %d candidates" % len(kandidaten))

        gui.Settings["Fit_Workers"].set(2)
        gui.Settings["Fit_Generations"].set(60)
        gui.StartFit()
        t0 = time.time()
        while client.closed_tasks < client.opened_tasks and time.time() - t0 < 300:
            root.update()
            time.sleep(0.3)
        root.update()

        n_peaks = 0
        for i in range(len(gui.Data)):
            erg = gui.Data[i].peak_results
            if not erg:
                continue
            for n in range(len(erg["Ep"])):
                n_peaks += 1
                bericht.append("  Peak: curve %d  Ep=%.4f V  Ip=%.4e A" % (
                    gui.Data[i].id, erg["Ep"][n], erg["Ip"][n]))
        bericht.append("Peak fit    : %d peaks in %.1f s" % (n_peaks, time.time() - t0))

        if n_peaks == 0:
            raise RuntimeError("The fit returned no peaks (is pygmo missing?)")

        pfad_proj = os.path.join(os.environ.get("TEMP", "."), "cv-analyzer-selftest.cvproj")
        gui.SavePath = pfad_proj
        gui.Menu_Save()
        zurueck = projektdatei.laden(pfad_proj)
        bericht.append("Project file: OK (%d curves, %d peaks)" % (
            len(zurueck["Data"]),
            sum(len(c.peak_results["Ep"]) for c in zurueck["Data"] if c.peak_results)))

        # Check integration and the Excel export: this needs pandas,
        # openpyxl and the embedded matplotlib image.
        gui.Settings["Integrate_ERangeStart"].set(0.05)
        gui.Settings["Integrate_ERangeEnd"].set(0.45)
        gui.Settings["Integrate_Edl"].set(0.25)
        gui.Integrate()
        bericht.append("Integration : OK (%d rows)" % len(gui.ResultTable.GetValues()[0]))

        from cv_analyzer import main as mainmod
        ziel_xlsx = os.path.join(os.environ.get("TEMP", "."), "cv-analyzer-selftest.xlsx")
        if os.path.exists(ziel_xlsx):
            os.remove(ziel_xlsx)
        mainmod.FileDialog.asksavefilename = lambda *a, **k: ziel_xlsx
        gui.Menu_ExportPeaks_to_Excel()
        if os.path.isfile(ziel_xlsx):
            bericht.append("Excel export: OK (%s, %.1f kB)" % (
                os.path.basename(ziel_xlsx), os.path.getsize(ziel_xlsx) / 1024))
        else:
            raise RuntimeError("The Excel export did not create a file.")

        ok = True
    except Exception:
        bericht.append("FAILED:")
        bericht.append(traceback.format_exc())
    finally:
        if root is not None:
            try:
                root.destroy()
            except Exception:
                pass
        ordner = os.path.join(os.environ.get("LOCALAPPDATA", os.getcwd()), "CV-Analyzer")
        try:
            os.makedirs(ordner, exist_ok=True)
            with open(os.path.join(ordner, "selftest.log"), "w", encoding="utf-8") as f:
                f.write("\n".join(bericht) + "\n")
        except Exception:
            pass
        if sys.stdout is not None:
            try:
                print("\n".join(bericht))
            except Exception:
                pass
    return ok


if __name__ == "__main__":
    # This has to come first: the child process of a spawn-based fit
    # enters this same EXE again.
    multiprocessing.freeze_support()

    argumente = sys.argv[1:]
    if argumente and argumente[0] in ("--selftest", "-t"):
        ziel = argumente[1] if len(argumente) > 1 else None
        sys.exit(0 if _selftest(ziel) else 1)

    _starten()
