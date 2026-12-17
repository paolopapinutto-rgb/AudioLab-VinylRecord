"""Esportazione di una bozza nei file finali.

- Master: stessa frequenza della registrazione, in WAV 24 bit o 32 bit float.
  Se il formato è quello della registrazione il file viene copiato così
  com'è (identico al bit).
- Copia CD: 16 bit / 44,1 kHz. Ricampionamento polifase con filtro di Kaiser
  molto ripido (banda passante piatta fino a circa 20 kHz, attenuazione oltre
  100 dB sopra 22,05 kHz) e dither TPDF prima del passaggio a 16 bit.

Si lavora a blocchi: anche un lato intero a 192 kHz non riempie la memoria.
Il file viene scritto con un nome provvisorio e rinominato solo alla fine,
così un'esportazione annullata o fallita non lascia file a metà.
"""

import math
import os
import shutil

import numpy as np

import wavlive

FREQ_CD = 44100
BLOCCO = 1 << 18          # frame per blocco (~0,3 MB per canale a 32 bit)
ATTENUAZIONE_DB = 100.0   # sotto la banda passante, per il filtro di ricampionamento
TAGLIO_HZ = 21000.0       # centro della zona di transizione (per l'uscita a 44,1 kHz)
LARGHEZZA_HZ = 2100.0     # banda passante fino a ~19,95 kHz, arresto da ~22,05 kHz


class Annullato(Exception):
    pass


# ---------------------------------------------------------------- ricampionamento
def rapporto(sr_in, sr_out):
    g = math.gcd(int(sr_in), int(sr_out))
    return int(sr_out) // g, int(sr_in) // g      # su (p), giù (q)


def filtro(sr_in, sr_out):
    """Coefficienti FIR per resample_poly (che li moltiplica da sé per il fattore su)."""
    from scipy import signal
    p, q = rapporto(sr_in, sr_out)
    fs_su = float(sr_in) * p
    nyq_out = min(sr_in, sr_out) / 2.0
    taglio = min(TAGLIO_HZ * sr_out / FREQ_CD, nyq_out * 0.9524)
    larghezza = min(LARGHEZZA_HZ * sr_out / FREQ_CD, nyq_out * 0.0952)
    n, beta = signal.kaiserord(ATTENUAZIONE_DB, larghezza / (fs_su / 2.0))
    n |= 1                                       # lunghezza dispari: ritardo intero
    return signal.firwin(n, taglio, window=("kaiser", beta), fs=fs_su)


class Ricampionatore:
    """Ricampiona a blocchi dando lo stesso risultato che si avrebbe sul file intero."""

    def __init__(self, sr_in, sr_out, lettore):
        self.p, self.q = rapporto(sr_in, sr_out)
        self.h = filtro(sr_in, sr_out)
        self.r = lettore
        # margine in ingresso (multiplo di q) che copre mezzo filtro
        mezzo = len(self.h) / (2.0 * self.p) + 8
        self.margine = self.q * int(math.ceil(mezzo / self.q))
        self.passo = self.q * max(1, BLOCCO // self.q)     # blocco in ingresso
        self.totale_out = int(math.ceil(lettore.frame * self.p / float(self.q)))

    def blocchi(self):
        from scipy import signal
        n_in = self.r.frame
        fatti = 0
        inizio = 0
        while inizio < n_in:
            a = max(0, inizio - self.margine)
            b = min(n_in, inizio + self.passo + self.margine)
            x = self.r.leggi(a, b - a).astype(np.float64)
            y = signal.resample_poly(x, self.p, self.q, axis=0, window=self.h)
            # parte di uscita che corrisponde a [inizio, inizio + passo)
            da = (inizio - a) * self.p // self.q
            fine_out = min(self.totale_out, (inizio + self.passo) * self.p // self.q)
            quanti = fine_out - fatti
            yield y[da:da + quanti], min(inizio + self.passo, n_in)
            fatti = fine_out
            inizio += self.passo


# ---------------------------------------------------------------- dither
def dither_tpdf(x, rng, bit=16):
    """Aggiunge rumore TPDF di ±1 LSB (somma di due rumori uniformi)."""
    lsb = 1.0 / (1 << (bit - 1))
    rumore = (rng.random(x.shape) - rng.random(x.shape)) * lsb
    return x + rumore


# ---------------------------------------------------------------- file
def nome_libero(percorso):
    if not os.path.exists(percorso):
        return percorso
    base, est = os.path.splitext(percorso)
    k = 2
    while os.path.exists("%s (%d)%s" % (base, k, est)):
        k += 1
    return "%s (%d)%s" % (base, k, est)


def nome_base(bozza):
    """Nome dei file esportati: il nome della bozza, oppure data e ora."""
    import bozze
    n = bozze._pulisci_nome(bozza.nome)
    if n:
        return n
    return os.path.basename(bozza.cartella)[:19]


def _khz(sr):
    return ("%g" % (sr / 1000.0)).replace(".", ",")


def esporta(sorgente, destinazione, formato, sr_out=None, dither=False,
            avanzamento=None, annullato=None, seme=None):
    """Scrive `destinazione` da `sorgente` nel formato e frequenza chiesti.

    avanzamento(frazione) viene chiamata durante il lavoro; se annullato()
    diventa vera l'esportazione si ferma con Annullato.
    Restituisce dict con frame scritti e campioni tagliati (sopra 0 dBFS)."""
    avanzamento = avanzamento or (lambda f: None)
    annullato = annullato or (lambda: False)
    provvisorio = destinazione + ".parziale"
    info_src = wavlive.leggi_info(sorgente)
    sr_in = info_src["rate"]
    sr_out = int(sr_out or sr_in)
    tagliati = 0

    # stesso formato e frequenza: copia identica
    if sr_out == sr_in and info_src["formato"] == formato and not dither:
        shutil.copyfile(sorgente, provvisorio)
        os.replace(provvisorio, destinazione)
        avanzamento(1.0)
        return {"frame": info_src["frame"], "tagliati": 0, "copia": True}

    rng = np.random.default_rng(seme)
    w = None
    try:
        with wavlive.Lettore(sorgente) as r:
            w = wavlive.WavLive(provvisorio, sr_out, r.canali, formato)
            if sr_out == sr_in:
                def pezzi():
                    for k in range(0, r.frame, BLOCCO):
                        yield r.leggi(k, BLOCCO).astype(np.float64), min(k + BLOCCO, r.frame)
                sorgente_blocchi = pezzi()
            else:
                sorgente_blocchi = Ricampionatore(sr_in, sr_out, r).blocchi()
            for y, letti in sorgente_blocchi:
                if annullato():
                    raise Annullato()
                if dither:
                    y = dither_tpdf(y, rng, 16 if formato == "pcm16" else 24)
                if formato != "float32":
                    tagliati += int(np.count_nonzero(np.abs(y) >= 1.0))
                if not w.scrivi(y):
                    raise OSError("il file supera i 4 GB")
                avanzamento(letti / float(max(1, r.frame)))
            frame = w.frame
            w.chiudi()
            w = None
        os.replace(provvisorio, destinazione)
    finally:
        if w is not None:
            try:
                w.chiudi()
            except OSError:
                pass
        if os.path.exists(provvisorio):
            try:
                os.remove(provvisorio)
            except OSError:
                pass
    avanzamento(1.0)
    return {"frame": frame, "tagliati": tagliati, "copia": False}


def lavori(bozza, cartella, master=None, cd=False):
    """Elenco delle esportazioni da fare: lista di dict (tipo, percorso, formato, sr, dither).
    master: None, "pcm24" o "float32"."""
    d = bozza.dati
    base = nome_base(bozza)
    out = []
    if master:
        nome = "%s - master %s %s kHz.wav" % (
            base, {"pcm24": "24bit", "float32": "32bit float"}[master], _khz(d["frequenza"]))
        out.append({"tipo": "master", "percorso": os.path.join(cartella, nome),
                    "formato": master, "sr": d["frequenza"], "dither": False})
    if cd:
        nome = "%s - CD 16bit 44,1 kHz.wav" % base
        out.append({"tipo": "cd", "percorso": os.path.join(cartella, nome),
                    "formato": "pcm16", "sr": FREQ_CD, "dither": True})
    return out
