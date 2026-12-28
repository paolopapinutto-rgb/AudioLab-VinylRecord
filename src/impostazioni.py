"""Impostazioni del programma, salvate sul computer (registro di Windows o
preferenze del Mac) con QSettings."""

import os

from PySide6.QtCore import QSettings

import bozze

PREDEFINITE = {
    "tema": "auto",            # auto / chiaro / scuro
    "sorgente": "scheda",      # scheda / sistema (suono del computer, Windows)
    "driver": "",              # nome del driver (es. "ASIO")
    "scheda": "",              # nome della scheda
    "ingressi": "1-2",
    "frequenza": 96000,
    "formato": "pcm24",        # pcm24 / float32
    "esclusivo": True,         # WASAPI esclusivo
    "cartella": "",            # cartella principale (vuota = Documenti/AudioLab VinylRecord)
    "cartella_esporta": "",    # dove vanno i file esportati (vuota = <cartella>/Esportati)
    "esporta_master": True,
    "esporta_cd": True,
    "formato_master": "",      # pcm24 / float32 (vuoto = come la registrazione)
    "contenitore_master": "wav",       # wav / flac / aiff
    "contenitore_cd": "wav",           # wav / flac / aiff
    "esporta_mp3": False,
    "uscita_windows": "",              # Windows, suono del computer: uscita da registrare (ID)
    "salva_auto": "",                  # alla fine di ogni registrazione: "" / mp3 / flac / cd
    "salva_auto_solo": False,          # dopo il salvataggio automatico la bozza va nel cestino
    "controlla_aggiornamenti": True,   # controllo silenzioso all'avvio (si collega a GitHub)
    "percorso_audiooptimizer": "",     # exe (Windows) o .app (Mac); vuoto = cercato da solo
}


class Impostazioni:
    def __init__(self, qsettings=None):
        self.q = qsettings or QSettings("AudioLab", "VinylRecord")

    def get(self, chiave):
        pred = PREDEFINITE[chiave]
        v = self.q.value(chiave, pred)
        if isinstance(pred, bool):
            return v in (True, "true", "True", 1, "1")
        if isinstance(pred, int):
            try:
                return int(v)
            except (TypeError, ValueError):
                return pred
        return v if v is not None else pred

    def set(self, chiave, valore):
        self.q.setValue(chiave, valore)
        self.q.sync()

    def cartella(self):
        c = self.get("cartella")
        if c and os.path.isdir(c):
            return c
        return bozze.cartella_predefinita()

    def cartella_esporta(self):
        c = self.get("cartella_esporta")
        if c and os.path.isdir(c):
            return c
        return os.path.join(self.cartella(), "Esportati")
