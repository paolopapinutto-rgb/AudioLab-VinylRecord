"""Esportazione di una bozza nei file finali.

- Master: stessa frequenza della registrazione, in WAV 24 bit o 32 bit float.
  Se il formato è quello della registrazione il file viene copiato così
  com'è (identico al bit).
- Copia CD: 16 bit / 44,1 kHz. Ricampionamento polifase con filtro di Kaiser
  molto ripido (banda passante piatta fino a circa 20 kHz, attenuazione oltre
  100 dB sopra 22,05 kHz) e dither TPDF prima del passaggio a 16 bit.
- MP3 320 kbps (bitrate costante) a 44,1 kHz, dallo stesso ricampionamento.

Contenitori: WAV (scritto da wavlive), FLAC, AIFF e MP3 (scritti con
soundfile / libsndfile). Nei FLAC e negli MP3 il nome della bozza va nel titolo.

Si lavora a blocchi: anche un lato intero a 192 kHz non riempie la memoria.
Il file viene scritto con un nome provvisorio e rinominato solo alla fine,
così un'esportazione annullata o fallita non lascia file a metà.

Bilanciamento dei canali: si abbassa solo il canale più forte (mai alzare
l'altro, così non si rischia di tagliare). La registrazione nella bozza resta
com'è: la correzione va solo nei file esportati.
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


CONTENITORI = {
    # nome: (estensione, formati campione ammessi, descrizione)
    "wav": (".wav", ("pcm16", "pcm24", "float32"), "WAV"),
    "flac": (".flac", ("pcm16", "pcm24"), "FLAC"),
    "aiff": (".aiff", ("pcm16", "pcm24", "float32"), "AIFF"),
    "mp3": (".mp3", ("mp3",), "MP3"),
}
_SOTTOTIPI = {"pcm16": "PCM_16", "pcm24": "PCM_24", "float32": "FLOAT"}


class Annullato(Exception):
    pass


def formato_ammesso(contenitore, formato):
    """Il formato campione più vicino che il contenitore accetta (FLAC non ha float:
    si passa a 24 bit)."""
    ammessi = CONTENITORI[contenitore][1]
    if formato in ammessi:
        return formato
    return "pcm24" if "pcm24" in ammessi else ammessi[0]


class _ScrittoreSF:
    """FLAC, AIFF e MP3 con soundfile, con la stessa interfaccia di WavLive."""

    def __init__(self, percorso, rate, canali, contenitore, formato, titolo=""):
        import soundfile as sf
        if contenitore == "mp3":
            self.f = sf.SoundFile(percorso, "w", int(rate), int(canali), format="MP3",
                                  subtype="MPEG_LAYER_III", compression_level=0.0,
                                  bitrate_mode="CONSTANT")
        else:
            self.f = sf.SoundFile(percorso, "w", int(rate), int(canali),
                                  format=contenitore.upper(), subtype=_SOTTOTIPI[formato])
        if titolo:
            try:
                self.f.title = titolo
            except Exception:
                pass
        self.frame = 0

    def scrivi(self, blocco):
        a = np.asarray(blocco, dtype=np.float64)
        self.f.write(np.clip(a, -1.0, 1.0))
        self.frame += len(a)
        return True

    def chiudi(self):
        if self.f is not None:
            self.f.close()
            self.f = None


# ---------------------------------------------------------------- bilanciamento
SOGLIA_SILENZIO_DB = -60.0   # i blocchi più bassi (pause, solco vuoto) non contano
BLOCCO_MISURA_S = 0.4


def misura_bilanciamento(percorso, avanzamento=None, annullato=None):
    """Livello medio (RMS) di sinistro e destro sulla musica, saltando i silenzi.

    Restituisce dict sinistro_db, destro_db e differenza_db (destro meno
    sinistro: positiva se il destro è più forte); None se il file non è stereo
    o è tutto silenzio."""
    avanzamento = avanzamento or (lambda f: None)
    annullato = annullato or (lambda: False)
    with wavlive.Lettore(percorso) as r:
        if r.canali != 2 or r.frame == 0:
            return None
        n = max(1, int(r.rate * BLOCCO_MISURA_S))
        soglia = 10.0 ** (SOGLIA_SILENZIO_DB / 10.0)        # in potenza
        somma = np.zeros(2)
        conta = 0
        for k in range(0, r.frame, BLOCCO):
            if annullato():
                raise Annullato()
            x = r.leggi(k, BLOCCO).astype(np.float64)
            x = x - x.mean(axis=0)                           # niente componente continua
            m = len(x) // n
            if m == 0:
                pezzi = x[None, :, :]
            else:
                pezzi = x[:m * n].reshape(m, n, 2)
            potenza = (pezzi ** 2).mean(axis=1)              # (blocchi, canali)
            buoni = potenza.mean(axis=1) > soglia
            somma += (potenza[buoni] * n).sum(axis=0)
            conta += int(buoni.sum()) * n
            avanzamento(min(k + BLOCCO, r.frame) / float(r.frame))
    if conta == 0 or somma.min() <= 0:
        return None
    sx, dx = (10.0 * np.log10(somma / conta)).tolist()
    return {"sinistro_db": sx, "destro_db": dx, "differenza_db": dx - sx}


def guadagni(bilanciamento_db):
    """Guadagno per (sinistro, destro). bilanciamento_db > 0 abbassa il destro di
    tanti dB, < 0 abbassa il sinistro."""
    b = float(bilanciamento_db or 0.0)
    g = 10.0 ** (-abs(b) / 20.0)
    return np.array([1.0, g]) if b > 0 else np.array([g, 1.0])


def testo_bilanciamento(bilanciamento_db):
    b = float(bilanciamento_db or 0.0)
    if abs(b) < 0.05:
        return "nessuna correzione"
    return ("abbassa il destro di %.1f dB" if b > 0 else "abbassa il sinistro di %.1f dB") \
        % abs(b)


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
            avanzamento=None, annullato=None, seme=None, contenitore="wav", titolo="",
            bilanciamento=0.0):
    """Scrive `destinazione` da `sorgente` nel formato e frequenza chiesti
    (contenitore: wav, flac, aiff o mp3; per mp3 il formato è "mp3").
    bilanciamento: dB da togliere al destro (positivo) o al sinistro (negativo).

    avanzamento(frazione) viene chiamata durante il lavoro; se annullato()
    diventa vera l'esportazione si ferma con Annullato.
    Restituisce dict con frame scritti e campioni tagliati (sopra 0 dBFS)."""
    avanzamento = avanzamento or (lambda f: None)
    annullato = annullato or (lambda: False)
    base_d, est_d = os.path.splitext(destinazione)
    provvisorio = base_d + ".parziale" + est_d     # l'estensione resta (serve a libsndfile)
    info_src = wavlive.leggi_info(sorgente)
    sr_in = info_src["rate"]
    sr_out = int(sr_out or sr_in)
    tagliati = 0
    bilancia = info_src["canali"] == 2 and abs(float(bilanciamento or 0.0)) >= 0.05
    g = guadagni(bilanciamento) if bilancia else None

    # stesso formato e frequenza: copia identica
    if (contenitore == "wav" and sr_out == sr_in and info_src["formato"] == formato
            and not dither and not bilancia):
        shutil.copyfile(sorgente, provvisorio)
        os.replace(provvisorio, destinazione)
        avanzamento(1.0)
        return {"frame": info_src["frame"], "tagliati": 0, "copia": True}

    rng = np.random.default_rng(seme)
    w = None
    try:
        with wavlive.Lettore(sorgente) as r:
            if contenitore == "wav":
                w = wavlive.WavLive(provvisorio, sr_out, r.canali, formato)
            else:
                w = _ScrittoreSF(provvisorio, sr_out, r.canali, contenitore, formato, titolo)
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
                if bilancia:
                    y = y * g
                if dither:
                    y = dither_tpdf(y, rng, 16 if formato == "pcm16" else 24)
                if formato not in ("float32",):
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


def lavori(bozza, cartella, master=None, cd=False, contenitore_master="wav",
           contenitore_cd="wav", mp3=False):
    """Elenco delle esportazioni da fare: lista di dict (tipo, percorso, formato,
    contenitore, sr, dither, titolo). master: None, "pcm24" o "float32"."""
    d = bozza.dati
    base = nome_base(bozza)
    titolo = bozza.nome or ""
    out = []
    if master:
        formato = formato_ammesso(contenitore_master, master)
        nome = "%s - master %s %s kHz%s" % (
            base, {"pcm24": "24bit", "float32": "32bit float"}[formato], _khz(d["frequenza"]),
            CONTENITORI[contenitore_master][0])
        out.append({"tipo": "master", "percorso": os.path.join(cartella, nome),
                    "formato": formato, "contenitore": contenitore_master,
                    "sr": d["frequenza"], "dither": False, "titolo": titolo})
    if cd:
        nome = "%s - CD 16bit 44,1 kHz%s" % (base, CONTENITORI[contenitore_cd][0])
        out.append({"tipo": "cd", "percorso": os.path.join(cartella, nome),
                    "formato": "pcm16", "contenitore": contenitore_cd, "sr": FREQ_CD,
                    "dither": True, "titolo": titolo})
    if mp3:
        nome = "%s - MP3 320 kbps.mp3" % base
        out.append({"tipo": "mp3", "percorso": os.path.join(cartella, nome),
                    "formato": "mp3", "contenitore": "mp3", "sr": FREQ_CD,
                    "dither": False, "titolo": titolo})
    return out


# ---------------------------------------------------------------- salvataggio automatico
SALVA_AUTO = {
    "": "Niente (solo la bozza)",
    "mp3": "MP3 320 kbps",
    "flac": "FLAC (24 bit, frequenza della registrazione)",
    "cd": "WAV CD (16 bit, 44,1 kHz)",
}


def lavori_auto(bozza, cartella, scelta):
    """Lavoro del salvataggio automatico dopo lo Stop (lista, vuota se «niente»)."""
    if scelta == "mp3":
        return lavori(bozza, cartella, mp3=True)
    if scelta == "flac":
        return lavori(bozza, cartella, master="pcm24", contenitore_master="flac")
    if scelta == "cd":
        return lavori(bozza, cartella, cd=True, contenitore_cd="wav")
    return []
