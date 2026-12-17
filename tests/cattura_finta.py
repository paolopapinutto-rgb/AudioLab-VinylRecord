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
if cmd == "rotto":
    sys.stderr.write(json.dumps({"ok": False, "errore": "Nessuna uscita audio predefinita"}) + "\n")
    sys.exit(2)
sys.stderr.write(json.dumps({"ok": True, "rate": 48000, "canali": 2,
                             "dispositivo": "Altoparlanti finti"}) + "\n")
sys.stderr.flush()
stop = threading.Event()
threading.Thread(target=lambda: (sys.stdin.read(), stop.set()), daemon=True).start()
t = np.arange(480) / 48000.0
blocco = np.stack([0.5 * np.sin(2 * np.pi * 1000 * t)] * 2, axis=1).astype("<f4")
uscita = sys.stdout.buffer
try:
    while not stop.is_set():
        uscita.write(blocco.tobytes())
        uscita.flush()
        time.sleep(0.01)
except (BrokenPipeError, OSError):
    pass
