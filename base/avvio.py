"""Avvio di VinylRecord (la "base").

L'exe contiene Python, Qt, numpy, scipy, soundfile (FLAC, AIFF, MP3), sounddevice (con ASIO) e una copia interna del
programma. All'avvio, se accanto all'exe c'è la cartella `app` con un
aggiornamento compatibile, viene usato il codice di quella cartella; se
manca, o richiede una base più nuova, o non si avvia, si usa la copia interna.
"""

import importlib.abc
import importlib.util
import os
import re
import sys

os.environ.setdefault("SD_ENABLE_ASIO", "1")  # PortAudio con ASIO (Windows)

BASE_VERSIONE = 3
LINK_COMPLETO = ("https://github.com/paolopapinutto-rgb/AudioLab-VinylRecord/"
                 "releases/tag/sviluppo")
MODULI_APP = ("main", "tema", "impostazioni", "dispositivi", "registratore", "wavlive", "bozze",
              "vu", "esporta", "finestra_esporta", "finestra_info",
              "aggiorna", "cattura", "audiooptimizer")

sys.dont_write_bytecode = True


class _CercaApp(importlib.abc.MetaPathFinder):
    """Fa trovare per primi i moduli presenti nella cartella `app`."""

    def __init__(self, cartella):
        self.cartella = cartella

    def find_spec(self, nome, path=None, target=None):
        if "." in nome:
            return None
        f = os.path.join(self.cartella, nome + ".py")
        if os.path.isfile(f):
            return importlib.util.spec_from_file_location(nome, f)
        return None


def _cartella_programma():
    """Cartella che contiene il programma (e la cartella `app`).

    Windows: la cartella di VinylRecord.exe.
    Mac: la cartella che contiene VinylRecord.app (fuori dal pacchetto,
    così l'aggiornamento non tocca l'app firmata).
    """
    if getattr(sys, "frozen", False):
        exe = os.path.abspath(sys.executable)
        parti = exe.split(os.sep)
        for i in range(len(parti) - 1, 0, -1):
            if parti[i].endswith(".app") and parti[i + 1:i + 3] == ["Contents", "MacOS"]:
                return os.sep.join(parti[:i]) or os.sep
        return os.path.dirname(exe)
    return os.path.dirname(os.path.abspath(__file__))


def _base_minima(file_main):
    try:
        with open(file_main, encoding="utf-8") as f:
            m = re.search(r"^BASE_MINIMA\s*=\s*(\d+)", f.read(), re.M)
        return int(m.group(1)) if m else 1
    except OSError:
        return None


def _togli_moduli_app(cartella):
    for n in MODULI_APP:
        sys.modules.pop(n, None)
    sys.meta_path[:] = [m for m in sys.meta_path if not isinstance(m, _CercaApp)]
    norm = os.path.normcase(os.path.abspath(cartella))
    sys.path[:] = [p for p in sys.path
                   if not p or os.path.normcase(os.path.abspath(p)) != norm]


def _avviso(testo, solo_testo):
    """Messaggio all'utente (in modalità prova finisce solo nel risultato)."""
    if solo_testo:
        return
    from PySide6.QtWidgets import QApplication, QMessageBox
    app = QApplication.instance() or QApplication(sys.argv)
    box = QMessageBox()
    box.setWindowTitle("VinylRecord")
    box.setIcon(QMessageBox.Warning)
    box.setTextFormat(1)  # testo con link
    box.setText(testo)
    box.exec()
    return app


def carica():
    """Importa il modulo `main` dalla cartella app o dalla copia interna.

    Restituisce (modulo, origine, avviso)."""
    solo_testo = len(sys.argv) >= 2 and sys.argv[1].startswith("--")
    cartella = os.path.join(_cartella_programma(), "app")
    file_main = os.path.join(cartella, "main.py")
    avviso = ""

    if os.path.isfile(file_main):
        richiesta = _base_minima(file_main)
        if richiesta is not None and richiesta > BASE_VERSIONE:
            avviso = ("Questo aggiornamento richiede la base %d (hai la base %d).<br><br>"
                      "Scarica il pacchetto completo:<br><a href='%s'>%s</a><br><br>"
                      "Intanto si avvia la versione interna." %
                      (richiesta, BASE_VERSIONE, LINK_COMPLETO, LINK_COMPLETO))
            _avviso(avviso, solo_testo)
        else:
            sys.meta_path.insert(0, _CercaApp(cartella))
            try:
                import main
                return main, "cartella app", ""
            except Exception as e:  # aggiornamento rovinato: si usa la copia interna
                _togli_moduli_app(cartella)
                avviso = ("L'aggiornamento nella cartella app non si avvia:<br>%s<br><br>"
                          "Si avvia la versione interna." % e)
                _avviso(avviso, solo_testo)

    import main
    return main, "interna", avviso


def avvia():
    os.environ["VINYLRECORD_BASE"] = str(BASE_VERSIONE)
    main, origine, avviso = carica()
    os.environ["VINYLRECORD_ORIGINE"] = origine

    if len(sys.argv) >= 3 and sys.argv[1] == "--versione":
        with open(sys.argv[2], "w", encoding="utf-8") as f:
            f.write("app %s\nbase %d\norigine %s\n" % (main.VERSIONE, BASE_VERSIONE, origine))
            if avviso:
                f.write("avviso %s\n" % re.sub("<[^>]+>", " ", avviso))
        return
    main.main()


if __name__ == "__main__":
    avvia()
