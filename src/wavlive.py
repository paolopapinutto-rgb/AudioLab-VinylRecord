"""Scrittura di un file WAV "in diretta", resistente ai crash.

L'intestazione del file viene aggiornata più volte al secondo: se il programma
si chiude all'improvviso (o salta la corrente) il WAV resta leggibile fino
all'ultimo aggiornamento. `ripara()` sistema comunque le dimensioni scritte
nell'intestazione di un file rimasto a metà.

Formati: "pcm24" (24 bit intero), "float32" (32 bit virgola mobile) e
"pcm16" (16 bit intero, per la copia CD: il dither va aggiunto prima).
"""

import os
import struct
import time

import numpy as np

FORMATI = {
    # nome: (codice WAV, byte per campione, descrizione)
    "pcm24": (1, 3, "24 bit"),
    "float32": (3, 4, "32 bit float"),
    "pcm16": (1, 2, "16 bit"),
}

# formati in cui si registra (il 16 bit serve solo per esportare)
FORMATI_REGISTRAZIONE = ("pcm24", "float32")

# oltre questo limite un WAV normale non può andare (4 GB): ci fermiamo prima
LIMITE_DATI = 4_000_000_000

_OGNI_INTESTAZIONE = 0.5   # secondi tra un aggiornamento dell'intestazione e l'altro
_OGNI_FSYNC = 5.0          # secondi tra una scrittura forzata su disco e l'altra


def _intestazione(rate, canali, formato, n_byte_dati):
    codice, byte_c, _ = FORMATI[formato]
    blocco = canali * byte_c
    if formato == "float32":
        fmt = struct.pack("<HHIIHHH", codice, canali, rate, rate * blocco, blocco, byte_c * 8, 0)
        fact = b"fact" + struct.pack("<II", 4, n_byte_dati // blocco)
    else:
        fmt = struct.pack("<HHIIHH", codice, canali, rate, rate * blocco, blocco, byte_c * 8)
        fact = b""
    corpo = (b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt + fact +
             b"data" + struct.pack("<I", n_byte_dati))
    return b"RIFF" + struct.pack("<I", len(corpo) + n_byte_dati) + corpo


def in_byte(blocco, formato):
    """Converte un blocco float32 (campioni x canali) nei byte del formato scelto."""
    a = np.asarray(blocco, dtype=np.float32)
    if formato == "float32":
        return a.astype("<f4", copy=False).tobytes()
    if formato == "pcm16":
        v = np.clip(np.rint(a.astype(np.float64) * 32768.0), -32768, 32767).astype("<i2")
        return v.tobytes()
    # 24 bit: si arrotonda al valore intero più vicino, senza superare il fondo scala
    v = np.clip(np.rint(a.astype(np.float64) * 8388608.0), -8388608, 8388607).astype("<i4")
    return v.reshape(-1).view(np.uint8).reshape(-1, 4)[:, :3].tobytes()


class WavLive:
    """File WAV che cresce mentre si registra."""

    def __init__(self, percorso, rate, canali, formato="pcm24"):
        if formato not in FORMATI:
            raise ValueError("formato sconosciuto: %s" % formato)
        self.percorso = percorso
        self.rate = int(rate)
        self.canali = int(canali)
        self.formato = formato
        self.byte_per_frame = canali * FORMATI[formato][1]
        self.byte_dati = 0
        self.f = open(percorso, "w+b")   # anche in lettura: serve per la dissolvenza
        self._lung_intestazione = len(_intestazione(self.rate, self.canali, formato, 0))
        self.f.write(_intestazione(self.rate, self.canali, formato, 0))
        self.f.flush()
        self._ultima_intestazione = time.monotonic()
        self._ultimo_fsync = self._ultima_intestazione

    @property
    def frame(self):
        return self.byte_dati // self.byte_per_frame

    @property
    def secondi(self):
        return self.frame / float(self.rate)

    @property
    def pieno(self):
        return self.byte_dati >= LIMITE_DATI

    def scrivi(self, blocco):
        """Aggiunge un blocco (campioni x canali, float). Restituisce False se il
        file ha raggiunto il limite dei 4 GB (il blocco non viene scritto)."""
        dati = in_byte(blocco, self.formato)
        if self.byte_dati + len(dati) > LIMITE_DATI:
            return False
        self.f.write(dati)
        self.byte_dati += len(dati)
        ora = time.monotonic()
        if ora - self._ultima_intestazione >= _OGNI_INTESTAZIONE:
            self._aggiorna_intestazione()
            self._ultima_intestazione = ora
        if ora - self._ultimo_fsync >= _OGNI_FSYNC:
            self.f.flush()
            try:
                os.fsync(self.f.fileno())
            except OSError:
                pass
            self._ultimo_fsync = ora
        return True

    def dissolvi_coda(self, n_frame):
        """Dissolvenza in uscita sugli ultimi n_frame già scritti (contro il clic
        quando si mette in pausa)."""
        n = int(min(n_frame, self.frame))
        if n <= 0:
            return
        self.f.flush()
        inizio = self.f.tell() - n * self.byte_per_frame
        self.f.seek(inizio)
        coda = _da_byte(self.f.read(n * self.byte_per_frame), self.formato, self.canali)
        rampa = np.linspace(1.0, 0.0, n, dtype=np.float64)[:, None]
        self.f.seek(inizio)
        self.f.write(in_byte(coda * rampa, self.formato))
        self.f.flush()

    def _aggiorna_intestazione(self):
        self.f.flush()
        fine = self.f.tell()
        self.f.seek(0)
        self.f.write(_intestazione(self.rate, self.canali, self.formato, self.byte_dati))
        self.f.seek(fine)
        self.f.flush()

    def chiudi(self):
        if self.f is None:
            return
        self._aggiorna_intestazione()
        try:
            os.fsync(self.f.fileno())
        except OSError:
            pass
        self.f.close()
        self.f = None


def leggi_info(percorso):
    """Legge l'intestazione: dict con rate, canali, formato, frame, offset_dati."""
    with open(percorso, "rb") as f:
        testa = f.read(12)
        if len(testa) < 12 or testa[:4] != b"RIFF" or testa[8:12] != b"WAVE":
            raise ValueError("non è un file WAV")
        info = {}
        while True:
            h = f.read(8)
            if len(h) < 8:
                break
            nome, dim = h[:4], struct.unpack("<I", h[4:])[0]
            if nome == b"fmt ":
                d = f.read(dim)
                codice, canali, rate, _, _, bit = struct.unpack("<HHIIHH", d[:16])
                info.update(rate=rate, canali=canali, bit=bit,
                            formato="float32" if codice == 3 else "pcm%d" % bit)
                if dim % 2:
                    f.read(1)
            elif nome == b"data":
                info["offset_dati"] = f.tell()
                info["byte_dati"] = dim
                break
            else:
                f.seek(dim + (dim % 2), 1)
        if "offset_dati" not in info or "rate" not in info:
            raise ValueError("intestazione WAV incompleta")
        info["byte_per_frame"] = info["canali"] * info["bit"] // 8
        info["frame"] = info["byte_dati"] // info["byte_per_frame"]
        return info


def ripara(percorso):
    """Corregge le dimensioni nell'intestazione di un WAV rimasto a metà
    (programma chiuso di colpo). Restituisce il numero di frame recuperati."""
    info = leggi_info(percorso)
    dim_file = os.path.getsize(percorso)
    byte_dati = dim_file - info["offset_dati"]
    byte_dati -= byte_dati % info["byte_per_frame"]
    byte_dati = max(0, min(byte_dati, LIMITE_DATI))
    formato = info["formato"]
    if formato not in FORMATI:
        raise ValueError("formato non gestito: %s" % formato)
    nuova = _intestazione(info["rate"], info["canali"], formato, byte_dati)
    if len(nuova) != info["offset_dati"]:
        raise ValueError("intestazione diversa da quella di VinylRecord")
    with open(percorso, "r+b") as f:
        f.write(nuova)
        f.truncate(info["offset_dati"] + byte_dati)
    return byte_dati // info["byte_per_frame"]


def _da_byte(grezzi, formato, canali):
    if formato == "float32":
        a = np.frombuffer(grezzi, dtype="<f4").copy()
    elif formato == "pcm16":
        a = (np.frombuffer(grezzi, dtype="<i2") / 32768.0).astype(np.float32)
    elif formato == "pcm24":
        b = np.frombuffer(grezzi, dtype=np.uint8).reshape(-1, 3)
        v = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) |
             (b[:, 2].astype(np.int32) << 16))
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        a = (v / 8388608.0).astype(np.float32)
    else:
        raise ValueError("formato non gestito: %s" % formato)
    return a.reshape(-1, canali)


class Lettore:
    """Legge un WAV a blocchi, senza caricarlo tutto in memoria."""

    def __init__(self, percorso):
        self.info = leggi_info(percorso)
        self.rate = self.info["rate"]
        self.canali = self.info["canali"]
        self.formato = self.info["formato"]
        self.frame = self.info["frame"]
        self.f = open(percorso, "rb")

    def leggi(self, inizio, n):
        """Frame da `inizio` a `inizio + n` (meno se il file finisce prima)."""
        inizio = max(0, int(inizio))
        n = max(0, min(int(n), self.frame - inizio))
        bpf = self.info["byte_per_frame"]
        self.f.seek(self.info["offset_dati"] + inizio * bpf)
        return _da_byte(self.f.read(n * bpf), self.formato, self.canali)

    def chiudi(self):
        self.f.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.chiudi()


def leggi(percorso):
    """Legge tutto il WAV (formati di VinylRecord) come array float32."""
    with Lettore(percorso) as r:
        return r.leggi(0, r.frame), r.rate
