"""Motore di registrazione.

- L'ingresso resta aperto per far vedere i livelli anche quando non si registra.
- Il callback audio fa solo il minimo indispensabile (copia del blocco e picchi):
  la scrittura su disco avviene in un thread separato, con una coda in mezzo,
  così il disco lento o l'interfaccia occupata non fanno perdere campioni.
- Ogni errore (driver che si ferma, scheda scollegata, disco pieno) chiude il
  file in modo pulito: quello che è stato registrato resta salvato.
"""

import queue
import threading
import time

import numpy as np

import dispositivi
from wavlive import WavLive

SOGLIA_CLIP = 0.9999   # campione a fondo scala: probabile clipping del convertitore
SOGLIA_MUSICA = 1e-6   # potenza media (−60 dB): sotto è silenzio e non conta per il bilanciamento
DISSOLVENZA_S = 0.010  # 10 ms di dissolvenza ai punti di pausa, contro i clic


class Registratore:
    def __init__(self, fabbrica_stream=None):
        # fabbrica_stream(**parametri) -> oggetto con start/stop/close/active (per le prove)
        self._fabbrica = fabbrica_stream
        self.stream = None
        self.config = None
        self._colonne = None
        self._lock = threading.Lock()
        self._picchi = None
        self._clip = None
        self._energia = None        # somma dei quadrati per canale, solo sulla musica
        self._frame_energia = 0
        self.dropout = 0
        self._coda = queue.Queue()
        self._scrivi = False
        self._wav = None
        self._thread = None
        self._wav_lock = threading.Lock()
        self._pausa = False
        self._entrata = 0           # frame di dissolvenza in entrata ancora da fare
        self.errore = None          # errore che ha fermato ingresso o registrazione
        self.motivo_stop = None     # perché la registrazione si è fermata da sola

    # ---------------- ingresso ----------------
    @property
    def aperto(self):
        return self.stream is not None

    def apri(self, indice, nome_hostapi, canali, frequenza, esclusivo=True, blocco=0,
             fabbrica=None):
        """Apre l'ingresso. Solleva l'eccezione del driver se non si apre.
        fabbrica: al posto della scheda, un'altra sorgente con la stessa interfaccia
        di sounddevice.InputStream (per esempio il suono del computer)."""
        self.chiudi()
        extra, n, colonne = dispositivi.impostazioni_driver(nome_hostapi, canali, esclusivo)
        self._colonne = colonne
        n_out = len(colonne)
        with self._lock:
            self._picchi = np.zeros(n_out, dtype=np.float32)
            self._clip = np.zeros(n_out, dtype=np.int64)
            self._energia = np.zeros(n_out, dtype=np.float64)
            self._frame_energia = 0
        self.dropout = 0
        self.errore = None
        parametri = dict(device=indice, channels=n, samplerate=frequenza, dtype="float32",
                         blocksize=blocco, latency="high", extra_settings=extra,
                         callback=self._callback)
        fabbrica = fabbrica or self._fabbrica
        if fabbrica is not None:
            s = fabbrica(**parametri)
        else:
            m = dispositivi.sd()
            if m is None:
                raise RuntimeError("libreria audio non disponibile: %s" %
                                   dispositivi.errore_libreria())
            s = m.InputStream(**parametri)
        try:
            s.start()
        except Exception:
            try:
                s.close()
            except Exception:
                pass
            raise
        self.stream = s
        # la frequenza vera dello stream (con la cattura del computer può essere diversa da
        # quella chiesta): è quella che va scritta nel file, altrimenti suona più lento o veloce
        vera = getattr(s, "samplerate", None)
        try:
            vera = int(round(float(vera))) if vera else int(frequenza)
        except (TypeError, ValueError):
            vera = int(frequenza)
        self.config = dict(indice=indice, driver=nome_hostapi, canali=list(canali),
                           frequenza=vera, esclusivo=esclusivo, n_canali=n_out,
                           richiesta=int(frequenza))

    def chiudi(self):
        """Chiude l'ingresso (e prima ferma un'eventuale registrazione)."""
        if self.registra:
            self.ferma()
        s, self.stream = self.stream, None
        if s is not None:
            for azione in (s.stop, s.close):
                try:
                    azione()
                except Exception:
                    pass

    def _callback(self, indata, frames, tempo, status):
        try:
            if status and getattr(status, "input_overflow", False):
                self.dropout += 1
            dati = indata[:, self._colonne] if self._colonne != list(range(indata.shape[1])) \
                else indata
            assoluti = np.abs(dati)
            p = assoluti.max(axis=0)
            c = (assoluti >= SOGLIA_CLIP).sum(axis=0)
            q = np.einsum("ij,ij->j", dati, dati, dtype=np.float64)   # somma dei quadrati
            musica = len(dati) > 0 and q.mean() > SOGLIA_MUSICA * len(dati)
            with self._lock:
                np.maximum(self._picchi, p, out=self._picchi)
                self._clip += c
                if musica:
                    self._energia += q
                    self._frame_energia += len(dati)
            if self._scrivi:
                self._coda.put(np.array(dati, dtype=np.float32, copy=True))
        except Exception as e:  # mai far cadere il driver per un errore nostro
            self.errore = e

    def leggi_livelli(self):
        """Picchi (lineari) dall'ultima lettura e conteggio dei clip; azzera i picchi."""
        with self._lock:
            if self._picchi is None:
                return None, None
            p = self._picchi.copy()
            self._picchi[:] = 0
            c = self._clip.copy()
        return p, c

    def leggi_energia(self):
        """Somma dei quadrati per canale e frame di musica dall'ultima lettura
        (i silenzi sono esclusi); azzera."""
        with self._lock:
            if self._energia is None:
                return None, 0
            e = self._energia.copy()
            n = self._frame_energia
            self._energia[:] = 0
            self._frame_energia = 0
        return e, n

    def azzera_clip(self):
        with self._lock:
            if self._clip is not None:
                self._clip[:] = 0

    def controlla(self):
        """Da chiamare spesso dall'interfaccia. Se il driver si è fermato da solo
        chiude tutto (salvando il file) e restituisce un messaggio, altrimenti None."""
        msg = None
        if self.stream is not None:
            attivo = True
            try:
                attivo = bool(self.stream.active)
            except Exception:
                attivo = False
            if not attivo:
                dettaglio = getattr(self.stream, "errore", None)
                msg = ("L'ingresso si è fermato: la scheda è stata scollegata o il driver "
                       "si è bloccato.")
                if dettaglio:
                    msg = "L'ingresso si è fermato: %s." % str(dettaglio).rstrip(".")
                if self.registra:
                    msg += " La registrazione è stata salvata fino a quel punto."
                self.chiudi()
        if self.motivo_stop and msg is None:
            msg, self.motivo_stop = self.motivo_stop, None
        return msg

    # ---------------- registrazione ----------------
    @property
    def registra(self):
        return self._wav is not None

    def avvia(self, percorso, formato):
        if not self.aperto:
            raise RuntimeError("ingresso chiuso")
        if self.registra:
            return
        self._coda = queue.Queue()
        self._wav = WavLive(percorso, self.config["frequenza"], self.config["n_canali"], formato)
        self.motivo_stop = None
        self._pausa = False
        self._entrata = 0
        self._thread = threading.Thread(target=self._scrittore, name="scrittura-wav",
                                        daemon=True)
        self._thread.start()
        self._scrivi = True

    def _scrittore(self):
        wav, coda = self._wav, self._coda
        while True:
            blocco = coda.get()
            if blocco is None:
                break
            try:
                if self._entrata > 0:
                    blocco = self._dissolvenza_entrata(blocco)
                with self._wav_lock:
                    scritto = wav.scrivi(blocco)
                if not scritto:
                    self._scrivi = False
                    self.motivo_stop = ("Registrazione fermata: il file ha raggiunto il limite "
                                        "di 4 GB dei WAV. Quanto registrato è salvato.")
                    break
            except OSError as e:
                self._scrivi = False
                self.motivo_stop = ("Registrazione fermata: errore di scrittura sul disco "
                                    "(disco pieno o scollegato?). Dettaglio: %s" % e)
                break

    def _dissolvenza_entrata(self, blocco):
        n_tot = max(1, int(DISSOLVENZA_S * self.config["frequenza"]))
        fatto = n_tot - self._entrata
        n = min(len(blocco), self._entrata)
        rampa = (np.arange(fatto, fatto + n, dtype=np.float32) + 1) / n_tot
        blocco = blocco.copy()
        blocco[:n] *= rampa[:, None]
        self._entrata -= n
        return blocco

    @property
    def in_pausa(self):
        return self._pausa

    def _svuota_coda(self, secondi=3.0):
        fine = time.monotonic() + secondi
        while (self._coda.qsize() > 0 and self._thread is not None and self._thread.is_alive()
               and time.monotonic() < fine):
            time.sleep(0.005)
        time.sleep(0.01)    # l'ultimo blocco preso dalla coda finisce di essere scritto

    def pausa(self):
        """Smette di scrivere (l'ingresso e i livelli restano attivi). Restituisce
        il punto della registrazione, in secondi, in cui si è messo in pausa."""
        if not self.registra or self._pausa:
            return None
        self._scrivi = False
        self._pausa = True
        self._svuota_coda()
        w = self._wav
        with self._wav_lock:
            try:
                w.dissolvi_coda(DISSOLVENZA_S * self.config["frequenza"])
            except OSError:
                pass
            return w.secondi

    def riprendi(self):
        if not self.registra or not self._pausa:
            return
        self._entrata = max(1, int(DISSOLVENZA_S * self.config["frequenza"]))
        self._pausa = False
        self._scrivi = True

    def ferma(self):
        """Ferma la registrazione e chiude il file. Restituisce secondi registrati."""
        if not self.registra:
            return 0.0
        self._pausa = False
        self._scrivi = False
        self._coda.put(None)
        if self._thread is not None:
            self._thread.join(timeout=30)
        wav, self._wav, self._thread = self._wav, None, None
        try:
            wav.chiudi()
        except OSError as e:
            self.motivo_stop = "Errore nel chiudere il file: %s" % e
        return wav.secondi

    def stato_registrazione(self):
        """(secondi, byte, blocchi in attesa di scrittura)."""
        w = self._wav
        if w is None:
            return 0.0, 0, 0
        # se lo scrittore si è fermato da solo (limite o disco), chiude il file
        if not self._scrivi and self._thread is not None and not self._thread.is_alive():
            secondi = w.secondi
            byte = w.byte_dati
            self.ferma()
            return secondi, byte, 0
        return w.secondi, w.byte_dati, self._coda.qsize()


def a_db(lineare):
    return 20.0 * np.log10(np.maximum(np.asarray(lineare, dtype=np.float64), 1e-9))

