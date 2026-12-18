"""Crea le immagini della guida: le finestre vere del programma, con una scheda
audio simulata (nessun driver vero).

Uso (dalla cartella del progetto):
    QT_QPA_PLATFORM=offscreen python strumenti/guida/immagini.py CARTELLA_IMMAGINI
"""

import json
import os
import shutil
import sys
import tempfile
import threading
import time
import types

import numpy as np

QUI = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(QUI, "..", "..", "src")
sys.path.insert(0, SRC)

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import bozze  # noqa: E402
import cattura  # noqa: E402
import dispositivi  # noqa: E402
import finestra_esporta  # noqa: E402
import impostazioni  # noqa: E402
import main  # noqa: E402
import registratore  # noqa: E402
import tema  # noqa: E402
import wavlive  # noqa: E402

USCITA = sys.argv[1] if len(sys.argv) > 1 else "immagini"
os.makedirs(USCITA, exist_ok=True)
SR = 96000
rng = np.random.default_rng(3)


def musica(secondi):
    """Segnale finto con l'andamento di un disco: rumore con colpi di cassa."""
    n = int(SR * secondi)
    a = 0.12 * rng.standard_normal((n, 2))
    t = np.arange(int(0.08 * SR)) / SR
    colpo = np.sin(2 * np.pi * 55 * t) * np.exp(-t * 28)
    for i in range(0, n - len(t), SR // 2):
        a[i:i + len(t)] += 0.55 * colpo[:, None]
    return np.clip(a, -0.7, 0.7).astype(np.float32) * np.array([1.0, 0.93], dtype=np.float32)


class SchedaFinta:
    """Al posto del driver: chiama il callback con l'audio a velocità reale."""

    def __init__(self, segnale, **p):
        self.cb, self.segnale, self.active = p["callback"], segnale, False

    def start(self):
        self.active = True
        threading.Thread(target=self._gira, daemon=True).start()

    def _gira(self):
        k, blocco = 0, 4800
        while self.active:
            b = self.segnale[k % (len(self.segnale) - blocco):][:blocco]
            self.cb(b, len(b), None, types.SimpleNamespace(input_overflow=False))
            k += blocco
            time.sleep(blocco / SR)

    def stop(self):
        self.active = False

    close = stop


dispositivi.errore_libreria = lambda: None
dispositivi.elenco_driver = lambda: [(0, "ASIO", "ASIO (consigliato)"),
                                     (1, "Windows WASAPI", "WASAPI"),
                                     (2, "MME", "MME (compatibilità)")]
dispositivi.elenco_schede = lambda i: [
    {"indice": 3, "nome": "PreSonus Quantum HD 2", "ingressi": 4, "frequenza": 96000}]
dispositivi.frequenze_possibili = lambda *a: [44100, 48000, 88200, 96000, 176400, 192000]
segnale = musica(20)
reg = registratore.Registratore(lambda **p: SchedaFinta(segnale, **p))

# sorgenti di Windows simulate: suono del computer e app
cattura.disponibile = lambda: True
cattura.info = lambda tempo=8: {"ok": True, "rate": 48000, "dispositivo": "Altoparlanti (Realtek)"}
cattura.sessioni = lambda tempo=8: {"ok": True, "per_app": True, "app": [
    {"pid": 4242, "nome": "Spotify", "exe": "Spotify.exe", "attiva": True},
    {"pid": 77, "nome": "Google Chrome", "exe": "chrome.exe", "attiva": False}]}
cattura.StreamCattura = lambda **p: SchedaFinta(segnale, **p)
cattura.fabbrica_app = lambda pid: (lambda **p: SchedaFinta(segnale, **p))

tema.scuro_di_sistema = lambda: False
app = QApplication([])
tema.applica(app, "chiaro")
radice = os.path.join(tempfile.gettempdir(), "VinylRecord guida")
shutil.rmtree(radice, ignore_errors=True)
os.makedirs(radice)
imp = impostazioni.Impostazioni(QSettings(os.path.join(radice, "imp.ini"), QSettings.IniFormat))
imp.set("cartella", radice)
imp.set("formato", "pcm24")

# due bozze già fatte, per l'elenco
for nome, durata in (("Pink Floyd - Animals lato A", 1268.4), ("Daft Punk - Discovery lato C", 742.1)):
    b = bozze.nuova(radice, nome, 96000, "pcm24", 2, "PreSonus Quantum HD 2", "ASIO")
    w = wavlive.WavLive(b.wav, 96000, 2, "pcm24")
    w.scrivi(segnale[:SR * 2])
    w.chiudi()
    b.aggiorna(stato="completa", durata=durata)
    time.sleep(1.1)


def aspetta(secondi):
    fine = time.time() + secondi
    while time.time() < fine:
        app.processEvents()
        time.sleep(0.02)


RIQUADRI = {}


def salva(widget, nome):
    aspetta(0.3)
    widget.grab().save(os.path.join(USCITA, nome))
    # posizione dei riquadri (per i ritagli nella guida)
    from PySide6.QtWidgets import QFrame, QLabel
    r = {}
    for fr in widget.findChildren(QFrame, "scheda"):
        titolo = [x.text() for x in fr.findChildren(QLabel, "sezione")]
        if titolo and fr.isVisible():
            p = fr.mapTo(widget, fr.rect().topLeft())
            r[titolo[0]] = [p.x() - 2, p.y() - 2, p.x() + fr.width() + 2, p.y() + fr.height() + 2]
    RIQUADRI[nome] = r
    with open(os.path.join(USCITA, "riquadri.json"), "w") as f:
        json.dump(RIQUADRI, f, indent=1)
    print("immagine:", nome)


f = main.Finestra(imp, reg)
f.resize(960, 1000)
f.show()
aspetta(1.5)
salva(f, "finestra.png")

f.ed_nome.setText("Pink Floyd - Animals lato B")
f.btn_rec.click()
aspetta(3.0)
salva(f, "registrazione.png")
f.btn_pausa.click()
aspetta(0.5)
f._aggiorna_stato()
salva(f, "pausa.png")
f.btn_pausa.click()
aspetta(1.0)
f.btn_rec.click()
aspetta(0.5)
salva(f, "bozze.png")

# sorgente: una singola app (Windows 11)
k = f.cb_sorgente.findData("app:spotify.exe")
f.cb_sorgente.setCurrentIndex(k)
aspetta(1.5)
salva(f, "sorgente_app.png")
f.cb_sorgente.setCurrentIndex(0)
aspetta(1.0)

# errore del driver, come lo vede l'utente
f._mostra_ingresso(dispositivi.messaggio_errore(
    RuntimeError("Error opening InputStream: Device unavailable [PaErrorCode -9985]"),
    "ASIO", 96000), False)
salva(f, "errore.png")

b = bozze.elenco(radice)[0]
imp.set("contenitore_cd", "flac")
imp.set("esporta_mp3", True)
d = finestra_esporta.FinestraEsporta(b, imp, f)
d.show()
salva(d, "esporta.png")
d.avvia()
d.aspetta(120)
salva(d, "esporta_fatto.png")
d.close()

import finestra_info  # noqa: E402
i = finestra_info.FinestraInfo(f, main.VERSIONE, "2", imp, os.path.join(SRC, "icona_256.png"))
i.show()
salva(i, "informazioni.png")
i.close()
f.close()
