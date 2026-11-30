"""Create the ``.ico`` file for the EXE from ``cv_analyzer/Icon.png``.

Windows only accepts ICO files for the program icon. The PNG source is
100x100 pixels, so it is stored in several sizes (16 to 256) — that way the
task bar and the file explorer both show a sharp icon at any zoom level.

Usage::

    python packaging/make_icon.py
"""

import os
import sys

from PIL import Image

GROESSEN = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUELLE = os.path.join(WURZEL, "cv_analyzer", "Icon.png")
ZIEL_ORDNER = os.path.join(WURZEL, "packaging", ".build")
ZIEL = os.path.join(ZIEL_ORDNER, "Icon.ico")


def main():
    if not os.path.isfile(QUELLE):
        print("Source file missing: %s" % QUELLE, file=sys.stderr)
        return 1

    os.makedirs(ZIEL_ORDNER, exist_ok=True)
    bild = Image.open(QUELLE).convert("RGBA")

    # The source is only 100x100 pixels. It is therefore upscaled for the
    # large icon formats — otherwise Pillow does not produce 128/256
    # variants and the file explorer shows a pixelated icon.
    groesste = max(groesse for groesse, _ in GROESSEN)
    if bild.width < groesste or bild.height < groesste:
        faktor = groesste / max(bild.width, bild.height)
        neu = (max(1, round(bild.width * faktor)), max(1, round(bild.height * faktor)))
        bild = bild.resize(neu, Image.LANCZOS)

    bild.save(ZIEL, format="ICO", sizes=GROESSEN)
    print("Icon created: %s (%d bytes)" % (ZIEL, os.path.getsize(ZIEL)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
