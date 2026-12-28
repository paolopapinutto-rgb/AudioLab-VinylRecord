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
import posixpath
import subprocess
import sys
import threading
import types

import numpy as np

NOME_EXE = "vr_cattura_mac" if sys.platform == "darwin" else "vr_cattura.exe"
_SENZA_FINESTRA = 0x08000000 if sys.platform == "win32" else 0   # CREATE_NO_WINDOW
MAC = sys.platform == "darwin"


_SCELTO = None        # programma di cattura che parte davvero (Mac: il primo che risponde)
_PROBLEMA = None      # Mac: "manca" o "bloccato" se nessuno parte


def _candidati():
    """Cartella app (aggiornabile) e, sul Mac, la copia dentro VinylRecord.app: serve
    quando la cartella app manca, è bloccata da macOS o l'app gira dal .dmg."""
    c = [os.path.join(os.path.dirname(os.path.abspath(__file__)), NOME_EXE)]
    if MAC and getattr(sys, "frozen", False):
        c.append(os.path.join(os.path.dirname(os.path.abspath(sys.executable)), NOME_EXE))
    return c


def _sblocca(cartella):
    """Mac: toglie il «blocco dei file scaricati» (quarantena) dai file di VinylRecord.
    Sono file dell'utente: non serve la password. Su una cartella di sola lettura
    (app avviata dal .dmg) non riesce, e va bene così."""
    try:
        subprocess.run(["/usr/bin/xattr", "-dr", "com.apple.quarantine", cartella],
                       capture_output=True, timeout=20, stdin=subprocess.DEVNULL)
    except Exception:
        pass


def _parte(p):
    try:
        if not os.access(p, os.X_OK):          # gli zip degli aggiornamenti perdono il permesso
            os.chmod(p, 0o755)
        r = subprocess.run([p, "--versione"], capture_output=True, timeout=15,
                           stdin=subprocess.DEVNULL)
        return r.returncode == 0 and b"vr_cattura" in r.stdout
    except Exception:
        return False


def percorso():
    global _SCELTO, _PROBLEMA
    if _SCELTO:
        return _SCELTO
    candidati = [p for p in _candidati() if os.path.isfile(p)]
    if not candidati:
        _PROBLEMA = "manca"
        return _candidati()[0]
    if not MAC:
        _SCELTO = candidati[0]
        return _SCELTO
    _sblocca(os.path.dirname(candidati[0]))
    for p in candidati:
        if _parte(p):
            _SCELTO, _PROBLEMA = p, None
            return p
    _PROBLEMA = "bloccato"
    return candidati[0]


def problema():
    """Mac: None se il programma di cattura parte, altrimenti "manca" o "bloccato"."""
    percorso()
    return _PROBLEMA


def traslocata():
    """Mac: macOS fa girare l'app da una posizione temporanea (avviata dal .dmg o
    lasciata dove è stata scaricata, senza spostarla)."""
    return MAC and "/AppTranslocation/" in os.path.abspath(sys.executable)


def disponibile():
    if sys.platform not in ("win32", "darwin"):
        return False
    p = percorso()
    return os.path.isfile(p) and (not MAC or _SCELTO is not None)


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


def info(tempo=8, uscita=None):
    """dict con ok, rate, dispositivo (oppure ok False ed errore). uscita: su Windows l'ID
    di un'uscita scelta invece di quella predefinita."""
    try:
        r = subprocess.run(_comando("info", uscita) if uscita else _comando("info"),
                           capture_output=True, timeout=tempo,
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


def instrada(pid, uscita="", tempo=8):
    """Windows: manda l'audio dell'app PID sull'uscita (ID; "" = di nuovo la predefinita),
    come Impostazioni → Audio → Mixer volume. (ok, errore)."""
    try:
        args = ("instrada", str(int(pid))) + ((uscita,) if uscita else ())
        r = subprocess.run(_comando(*args), capture_output=True, timeout=tempo,
                           stdin=subprocess.DEVNULL, creationflags=_SENZA_FINESTRA)
        d = _json(r.stdout.decode("utf-8", "replace") + "\n" + r.stderr.decode("utf-8", "replace")) or {}
    except Exception as e:
        return False, str(e)
    return bool(d.get("ok")), d.get("errore", "")


def instradamento(pid, tempo=8):
    """Windows: ID dell'uscita su cui va l'app ("" = la predefinita, None = non si sa)."""
    try:
        r = subprocess.run(_comando("instradamento", str(int(pid))), capture_output=True,
                           timeout=tempo, stdin=subprocess.DEVNULL, creationflags=_SENZA_FINESTRA)
        d = _json(r.stdout.decode("utf-8", "replace")) or {}
    except Exception:
        return None
    return d.get("uid") if d.get("ok") else None


def fabbrica_sistema(uscita=None):
    """Suono del computer: tutta l'uscita predefinita o, su Windows, quella scelta (per
    esempio Cavo 1 di AudioLoopBack) senza cambiare la predefinita."""
    def fabbrica(**parametri):
        return StreamCattura(comando=("sistema", uscita) if uscita else ("sistema",), **parametri)
    return fabbrica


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


# ---------------------------------------------------------------- AudioLab Cavo (Mac)
CARTELLA_HAL = "/Library/Audio/Plug-Ins/HAL"
NOME_CAVO = "AudioLabCavo.driver"


def zip_cavo():
    """Il driver zippato: nella cartella app o, se manca, dentro VinylRecord.app."""
    posti = [os.path.dirname(os.path.abspath(__file__))]
    if getattr(sys, "frozen", False):
        posti.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(sys.executable))),
                                  "Resources"))
    for c in posti:
        p = os.path.join(c, NOME_CAVO + ".zip")
        if os.path.isfile(p):
            return p
    return None


def cavo_installato():
    return MAC and os.path.isdir(posixpath.join(CARTELLA_HAL, NOME_CAVO))


def _q(testo):
    """Tra apici per la shell."""
    return "'" + str(testo).replace("'", "'\\''") + "'"


def comando_cavo(installa, zip_path=None):
    """Comando di shell (da eseguire come amministratore) che installa o toglie il cavo
    e fa ripartire Core Audio."""
    dest = posixpath.join(CARTELLA_HAL, NOME_CAVO)    # percorsi del Mac anche nelle prove su Windows
    parti = ["rm -rf %s" % _q(dest)]
    if installa:
        parti = ["mkdir -p %s" % _q(CARTELLA_HAL)] + parti + [
            "/usr/bin/ditto -x -k %s %s" % (_q(zip_path), _q(CARTELLA_HAL)),
            "( /usr/bin/xattr -dr com.apple.quarantine %s || true )" % _q(dest),
            "chown -R root:wheel %s" % _q(dest)]
    parti.append("killall -9 coreaudiod || true")
    return " && ".join(parti[:-1]) + " ; " + parti[-1]


def _esegui_come_amministratore(comando, perche):
    da_applescript = comando.replace("\\", "\\\\").replace('"', '\\"')
    script = ('do shell script "%s" with administrator privileges with prompt "%s"'
              % (da_applescript, perche.replace('"', "'")))
    r = subprocess.run(["/usr/bin/osascript", "-e", script], capture_output=True, timeout=300)
    if r.returncode != 0:
        testo = r.stderr.decode("utf-8", "replace").strip()
        if "-128" in testo:
            return False, "annullato"
        return False, testo or "codice %s" % r.returncode
    return True, ""


def _uscita():
    try:
        r = subprocess.run(_comando("uscita"), capture_output=True, timeout=8,
                           stdin=subprocess.DEVNULL)
        return _json(r.stdout.decode("utf-8", "replace")) or {}
    except Exception:
        return {}


def microfono(tempo=8):
    """Mac: permesso di usare gli ingressi audio («Microfono» in Privacy e sicurezza):
    concesso, negato, limitato, da_chiedere; None se non si sa."""
    if not (MAC and disponibile()):
        return None
    try:
        r = subprocess.run(_comando("microfono"), capture_output=True, timeout=tempo,
                           stdin=subprocess.DEVNULL)
        return (_json(r.stdout.decode("utf-8", "replace")) or {}).get("stato")
    except Exception:
        return None


def uscite(tempo=8):
    """Uscite audio (Mac: casse, cuffie, schede vere; Windows: tutte quelle attive, cavi
    virtuali compresi) e quella attuale.
    dict con ok, attuale (UID) e uscite: lista di dict uid, nome."""
    try:
        r = subprocess.run(_comando("uscite"), capture_output=True, timeout=tempo,
                           stdin=subprocess.DEVNULL, creationflags=_SENZA_FINESTRA)
        d = _json(r.stdout.decode("utf-8", "replace")) or {}
    except Exception as e:
        d = {"ok": False, "errore": str(e)}
    d.setdefault("uscite", [])
    return d


def frequenze(uid, tempo=8):
    """Mac: frequenze che l'uscita accetta e quella attuale (dict ok, attuale, frequenze)."""
    try:
        r = subprocess.run(_comando("frequenze", uid), capture_output=True, timeout=tempo,
                           stdin=subprocess.DEVNULL)
        d = _json(r.stdout.decode("utf-8", "replace")) or {}
    except Exception as e:
        d = {"ok": False, "errore": str(e)}
    d.setdefault("frequenze", [])
    return d


def imposta_frequenza(uid, hz, tempo=8):
    """Mac: cambia la frequenza dell'uscita. Restituisce quella ottenuta (o None)."""
    try:
        r = subprocess.run(_comando("imposta_frequenza", uid, str(int(hz))), capture_output=True,
                           timeout=tempo, stdin=subprocess.DEVNULL)
        d = _json(r.stdout.decode("utf-8", "replace")) or {}
        return d.get("attuale") if d.get("ok") else None
    except Exception:
        return None


def imposta_uscita(uid, tempo=8):
    """Mac: cambia l'uscita audio del Mac."""
    try:
        r = subprocess.run(_comando("imposta_uscita", uid), capture_output=True, timeout=tempo,
                           stdin=subprocess.DEVNULL)
        return bool((_json(r.stdout.decode("utf-8", "replace")) or {}).get("ok"))
    except Exception:
        return False


def installa_cavo(installa=True, attesa=20):
    """Installa (o toglie) AudioLab Cavo chiedendo la password di amministratore.
    Dopo l'installazione macOS tende a scegliere il cavo come uscita: si rimette
    quella di prima. Restituisce (ok, messaggio)."""
    import time
    if not MAC:
        return False, "solo sul Mac"
    z = zip_cavo()
    if installa and not z:
        return False, "manca %s.zip nella cartella app" % NOME_CAVO
    prima = _uscita() if disponibile() else {}
    ok, msg = _esegui_come_amministratore(
        comando_cavo(installa, z),
        "VinylRecord vuole %s AudioLab Cavo (cavo audio virtuale)." % (
            "installare" if installa else "togliere"))
    if not ok:
        return False, msg
    if disponibile():
        fine = time.time() + attesa                      # Core Audio riparte
        while time.time() < fine:
            if bool(info(tempo=5).get("cavo")) == installa:
                break
            time.sleep(1)
        if prima.get("uid") and prima.get("vera"):
            try:
                subprocess.run(_comando("imposta_uscita", prima["uid"]), capture_output=True,
                               timeout=8, stdin=subprocess.DEVNULL)
            except Exception:
                pass
        if installa and not info(tempo=5).get("cavo"):
            return False, ("installato, ma macOS non lo vede ancora: riavvia il Mac. Se non compare "
                           "nemmeno dopo, Impostazioni di Sistema → Privacy e sicurezza potrebbe "
                           "chiedere di consentirlo.")
    return True, "installato" if installa else "tolto"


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
        self._richiesta = _altri.get("samplerate")
        self.p = None
        self.info = None
        self.errore = None
        self._fine = False
        self._lettore = None

    @property
    def active(self):
        return self.p is not None and self.p.poll() is None and not self._fine

    @property
    def samplerate(self):
        """Frequenza vera dell'audio che arriva (quella che il programma di cattura dichiara
        partendo). Può essere diversa dall'uscita: la cattura della singola app su Windows
        arriva sempre a 48 kHz, e sul Mac la cattura può restare alla sua frequenza."""
        try:
            return int((self.info or {}).get("rate") or self._richiesta or 0) or None
        except (TypeError, ValueError):
            return self._richiesta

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
