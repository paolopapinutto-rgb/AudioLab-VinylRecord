"""Sorgenti «Suono del computer» e «singola app»: registrano quello che esce
dagli altoparlanti o dalle cuffie predefiniti, tutto o di una sola app.

La cattura vera la fa un piccolo programma nella cartella app accanto a questo
file: su Windows vr_cattura.exe (loopback di WASAPI, cartella cattura/windows;
la singola app richiede Windows 11), sul Mac vr_cattura_mac (process tap di Core
Audio, cartella cattura/mac; richiede macOS 14.2). Tutti e due
scrive l'audio su stdout (float32, 2 canali alternati) e i messaggi su stderr
(righe JSON). StreamCattura si comporta come un InputStream di sounddevice,
così il Registratore lo usa come una scheda qualsiasi.
"""

import json
import os
import subprocess
import sys
import threading
import types

import numpy as np

NOME_EXE = "vr_cattura_mac" if sys.platform == "darwin" else "vr_cattura.exe"
_SENZA_FINESTRA = 0x08000000 if sys.platform == "win32" else 0   # CREATE_NO_WINDOW
MAC = sys.platform == "darwin"


def percorso():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), NOME_EXE)


def disponibile():
    if sys.platform not in ("win32", "darwin") or not os.path.isfile(percorso()):
        return False
    if MAC and not os.access(percorso(), os.X_OK):
        try:                         # gli zip degli aggiornamenti perdono il permesso di esecuzione
            os.chmod(percorso(), 0o755)
        except OSError:
            return False
    return True


def permesso_nel_pacchetto():
    """Mac: l'app compilata deve dichiarare il permesso per l'audio di sistema
    (NSAudioCaptureUsageDescription), altrimenti macOS dà solo silenzio. Le basi
    più vecchie non ce l'hanno: serve il .dmg nuovo. Fuori dall'app compilata
    (prove, sviluppo) si considera presente."""
    if not MAC or not getattr(sys, "frozen", False):
        return True
    plist = os.path.join(os.path.dirname(os.path.dirname(sys.executable)), "Info.plist")
    try:
        import plistlib
        with open(plist, "rb") as f:
            return "NSAudioCaptureUsageDescription" in plistlib.load(f)
    except Exception:
        return True


def _comando(*argomenti):
    return [percorso()] + list(argomenti)


def _json(testo):
    """Ultima riga JSON valida di un testo (None se non ce n'è)."""
    for riga in reversed((testo or "").splitlines()):
        riga = riga.strip()
        if riga.startswith("{"):
            try:
                return json.loads(riga)
            except ValueError:
                pass
    return None


def info(tempo=8):
    """dict con ok, rate, dispositivo (oppure ok False ed errore)."""
    try:
        r = subprocess.run(_comando("info"), capture_output=True, timeout=tempo,
                           stdin=subprocess.DEVNULL, creationflags=_SENZA_FINESTRA)
    except Exception as e:
        return {"ok": False, "errore": "il programma di cattura non parte: %s" % e}
    d = _json(r.stdout.decode("utf-8", "replace") + "\n" + r.stderr.decode("utf-8", "replace"))
    if d is None:
        return {"ok": False, "errore": "il programma di cattura non risponde (codice %s)"
                % r.returncode}
    return d


def sessioni(tempo=8):
    """App che hanno l'audio aperto: dict con ok, per_app (Windows 11) e app, una
    lista di dict con pid, nome, exe, attiva."""
    try:
        r = subprocess.run(_comando("sessioni"), capture_output=True, timeout=tempo,
                           stdin=subprocess.DEVNULL, creationflags=_SENZA_FINESTRA)
    except Exception as e:
        return {"ok": False, "errore": str(e), "per_app": False, "app": []}
    d = _json(r.stdout.decode("utf-8", "replace") + "\n" + r.stderr.decode("utf-8", "replace"))
    if not d:
        return {"ok": False, "errore": "nessuna risposta", "per_app": False, "app": []}
    d.setdefault("app", [])
    d.setdefault("per_app", False)
    d["app"].sort(key=lambda a: (not a.get("attiva"), str(a.get("nome", "")).lower()))
    return d


def fabbrica_cavo():
    """Mac: cattura con AudioLab Cavo (uscita attuale + cavo, registra dal cavo)."""
    def fabbrica(**parametri):
        return StreamCattura(comando=("cavo",), **parametri)
    return fabbrica


def ripristina_uscita(tempo=8):
    """Mac: se una cattura col Cavo si è interrotta di colpo, rimette l'uscita di prima."""
    if not (MAC and disponibile()):
        return None
    try:
        r = subprocess.run(_comando("ripristina"), capture_output=True, timeout=tempo,
                           stdin=subprocess.DEVNULL)
        return _json(r.stdout.decode("utf-8", "replace"))
    except Exception:
        return None


def fabbrica_app(pid):
    """Fabbrica di stream per il Registratore che cattura solo l'app `pid`."""
    def fabbrica(**parametri):
        return StreamCattura(comando=("app", str(int(pid))), **parametri)
    return fabbrica


class StreamCattura:
    """Come sounddevice.InputStream: start/stop/close/active e callback con blocchi
    float32 (campioni x 2)."""

    BLOCCO = 2048   # frame per chiamata del callback (circa 40 ms a 48 kHz)

    def __init__(self, callback=None, comando=("sistema",), **_altri):
        self.callback = callback
        self.comando = tuple(comando)
        self.p = None
        self.info = None
        self.errore = None
        self._fine = False
        self._lettore = None

    @property
    def active(self):
        return self.p is not None and self.p.poll() is None and not self._fine

    def start(self):
        self._fine = False
        self.p = subprocess.Popen(_comando(*self.comando), stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
                                  creationflags=_SENZA_FINESTRA)
        riga = [b""]

        def leggi_testa():
            try:
                riga[0] = self.p.stderr.readline()
            except Exception:
                pass

        t = threading.Thread(target=leggi_testa, daemon=True)
        t.start()
        t.join(10)
        d = _json(riga[0].decode("utf-8", "replace"))
        if not d or not d.get("ok"):
            self.stop()
            raise RuntimeError((d or {}).get("errore") or "il programma di cattura non risponde")
        self.info = d
        threading.Thread(target=self._messaggi, daemon=True).start()
        self._lettore = threading.Thread(target=self._leggi, name="cattura", daemon=True)
        self._lettore.start()

    def _messaggi(self):
        try:
            for riga in self.p.stderr:
                d = _json(riga.decode("utf-8", "replace"))
                if d and not d.get("ok"):
                    self.errore = d.get("errore")
        except Exception:
            pass

    def _leggi(self):
        stato = types.SimpleNamespace(input_overflow=False)
        resto = b""
        try:
            while True:
                dati = self.p.stdout.read(self.BLOCCO * 8)
                if not dati:
                    break
                resto += dati
                utili = len(resto) - len(resto) % 8
                if utili:
                    a = np.frombuffer(resto[:utili], dtype="<f4").reshape(-1, 2)
                    resto = resto[utili:]
                    if self.callback is not None:
                        self.callback(a, len(a), None, stato)
        except Exception as e:
            self.errore = self.errore or str(e)
        self._fine = True

    def stop(self):
        p = self.p
        if p is None:
            return
        try:
            p.stdin.close()          # vr_cattura si ferma quando stdin si chiude
        except Exception:
            pass
        try:
            p.wait(timeout=3)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass
        self._fine = True

    close = stop
