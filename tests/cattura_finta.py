"""Finto vr_cattura.exe per le prove su Linux/Mac: stessi messaggi, audio di prova."""

import json
import sys
import threading
import time

import numpy as np

cmd = sys.argv[1] if len(sys.argv) > 1 else ""
if cmd == "info":
    print(json.dumps({"ok": True, "rate": 48000, "canali": 2, "dispositivo": "Altoparlanti finti"}))
    sys.exit(0)
if cmd == "sessioni":
    print(json.dumps({"ok": True, "build": 22631, "per_app": True, "app": [
        {"pid": 4242, "nome": "Spotify", "exe": "Spotify.exe", "attiva": True},
        {"pid": 77, "nome": "Google Chrome", "exe": "chrome.exe", "attiva": False}]}))
    sys.exit(0)
if cmd == "sessioni10":
    print(json.dumps({"ok": True, "build": 19045, "per_app": False, "app": []}))
    sys.exit(0)
if cmd == "rotto":
    sys.stderr.write(json.dumps({"ok": False, "errore": "Nessuna uscita audio predefinita"}) + "\n")
    sys.exit(2)
ampiezza = 0.5
if cmd == "app":
    if sys.argv[2] != "4242":
        sys.stderr.write(json.dumps({"ok": False, "errore": "app non trovata"}) + "\n")
        sys.exit(2)
    ampiezza = 0.25
sys.stderr.write(json.dumps({"ok": True, "rate": 48000, "canali": 2,
                             "dispositivo": "Altoparlanti finti"}) + "\n")
sys.stderr.flush()
stop = threading.Event()
threading.Thread(target=lambda: (sys.stdin.read(), stop.set()), daemon=True).start()
t = np.arange(480) / 48000.0
blocco = np.stack([ampiezza * np.sin(2 * np.pi * 1000 * t)] * 2, axis=1).astype("<f4")
uscita = sys.stdout.buffer
try:
    while not stop.is_set():
        uscita.write(blocco.tobytes())
        uscita.flush()
        time.sleep(0.01)
except (BrokenPipeError, OSError):
    pass
