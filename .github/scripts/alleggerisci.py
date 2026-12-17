"""Toglie dalla base compilata le parti di Qt che il programma non usa.

Uso: python alleggerisci.py CARTELLA
Se dopo la potatura il programma non partisse, la prova della finestra nella
compilazione lo segnala subito.
"""

import fnmatch
import os
import shutil
import sys

FILE = ["qt6qml*", "qt6quick*", "qt6pdf*", "qt6virtualkeyboard*", "qt6network*",
        "libqt6qml*", "libqt6quick*", "libqt6pdf*", "libqt6virtualkeyboard*", "libqt6network*",
        "opengl32sw.dll"]
CARTELLE = ["qtqml.framework", "qtquick.framework", "qtqmlmodels.framework",
            "qtqmlworkerscript.framework", "qtqmlmeta.framework", "qtpdf.framework",
            "qtvirtualkeyboard.framework", "qtvirtualkeyboardqml.framework", "qtnetwork.framework",
            "platforminputcontexts", "qmltooling", "networkinformation", "tls"]
IMMAGINI_DA_TENERE = ["qico*", "qjpeg*", "qicns*", "libqico*", "libqjpeg*", "libqicns*"]


def peso(p):
    if os.path.islink(p):
        return 0
    if os.path.isfile(p):
        return os.path.getsize(p)
    t = 0
    for r, _d, fs in os.walk(p):
        for f in fs:
            fp = os.path.join(r, f)
            if not os.path.islink(fp):
                t += os.path.getsize(fp)
    return t


def togli(p, conto):
    conto[0] += peso(p)
    if os.path.isdir(p) and not os.path.islink(p):
        shutil.rmtree(p)
    else:
        os.remove(p)
    print("tolto:", p)


def main(radice):
    conto = [0]
    for r, dirs, files in os.walk(radice, topdown=True):
        for d in list(dirs):
            if d.lower() in CARTELLE:
                togli(os.path.join(r, d), conto)
                dirs.remove(d)
        base = os.path.basename(r).lower()
        for f in files:
            p = os.path.join(r, f)
            n = f.lower()
            if not os.path.lexists(p):
                continue
            if any(fnmatch.fnmatch(n, m) for m in FILE):
                togli(p, conto)
            elif base == "imageformats" and not any(fnmatch.fnmatch(n, m) for m in IMMAGINI_DA_TENERE):
                togli(p, conto)
            elif base == "translations" and n.endswith(".qm") and not n.endswith("_it.qm"):
                togli(p, conto)
    # collegamenti (symlink) rimasti senza destinazione: sul Mac la firma li rifiuta
    for r, dirs, files in os.walk(radice):
        for n in dirs + files:
            p = os.path.join(r, n)
            if os.path.islink(p) and not os.path.exists(p):
                os.remove(p)
                print("collegamento orfano tolto:", p)
    print("Spazio risparmiato: %.1f MB" % (conto[0] / 1048576))


if __name__ == "__main__":
    main(sys.argv[1])
