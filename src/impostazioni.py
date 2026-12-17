"""Impostazioni del programma, salvate sul computer (registro di Windows o
preferenze del Mac) con QSettings."""

import os

from PySide6.QtCore import QSettings

import bozze

PREDEFINITE = {
    "tema": "auto",            # auto / chiaro / scuro
    "driver": "",              # nome del driver (es. "ASIO")
    "scheda": "",              # nome della scheda
    "ingressi": "1-2",
    "frequenza": 96000,
    "formato": "pcm24",        # pcm24 / float32
    "esclusivo": True,         # WASAPI esclusivo
    "cartella": "",            # cartella principale (vuota = Documenti/AudioLab VinylRecord)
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
