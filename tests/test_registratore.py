"""Prove del motore di registrazione con una scheda finta (nessun driver vero)."""

import os
import sys
import threading
import time
import types

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import registratore  # noqa: E402
import wavlive  # noqa: E402


class SchedaFinta:
    """Simula un InputStream: un thread chiama il callback con blocchi di audio."""

    def __init__(self, segnale, blocco=256, **parametri):
        self.p = parametri
        self.callback = parametri["callback"]
        self.segnale = segnale
        self.blocco = blocco
        self.active = False
        self._t = None
        self.overflow_al_blocco = None

    def start(self):
        self.active = True
        self._t = threading.Thread(target=self._gira, daemon=True)
        self._t.start()

    def _gira(self):
        k = 0
        n = 0
        while self.active and k < len(self.segnale):
            b = self.segnale[k:k + self.blocco]
            stato = types.SimpleNamespace(input_overflow=(n == self.overflow_al_blocco))
            self.callback(b, len(b), None, stato)
            k += self.blocco
            n += 1
            time.sleep(0.0005)
        self.finito = True

    def stop(self):
        self.active = False
        if self._t:
            self._t.join(1)

    def close(self):
        self.active = False


def _segnale(n=48000, canali=2):
    rng = np.random.default_rng(1)
    return (0.3 * rng.standard_normal((n, canali))).astype(np.float32)


def _reg(segnale, **kw):
    schede = []

    def fabbrica(**p):
        s = SchedaFinta(segnale, **p)
        for k, v in kw.items():
            setattr(s, k, v)
        schede.append(s)
        return s
    return registratore.Registratore(fabbrica), schede


def _aspetta(cond, secondi=10):
    fine = time.time() + secondi
    while time.time() < fine:
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_registra_tutto_il_segnale(tmp_path):
    seg = _segnale()
    reg, schede = _reg(seg)
    # si apre e subito si registra: si scrive tutto quello che arriva dopo l'avvio
    reg.apri(0, "Prova", [0, 1], 48000)
    reg.stream.stop()                        # pausa per avviare la registrazione prima
    reg.stream.segnale = seg
    schede[0].finito = False
    p = str(tmp_path / "r.wav")
    reg.avvia(p, "float32")
    reg.stream.start()
    assert _aspetta(lambda: getattr(schede[0], "finito", False))
    secondi = reg.ferma()
    assert abs(secondi - 1.0) < 1e-9
    b, sr = wavlive.leggi(p)
    assert sr == 48000
    assert np.array_equal(b, seg)
    reg.chiudi()


def test_solo_ingressi_scelti_e_picchi(tmp_path):
    seg = np.zeros((4096, 4), dtype=np.float32)
    seg[:, 2] = 0.5
    seg[100, 3] = 1.0      # un clip sull'ingresso 4
    reg, schede = _reg(seg)
    reg.apri(0, "Prova", [2, 3], 48000)
    assert schede[0].p["channels"] == 4      # driver non ASIO: si aprono 4 canali
    assert _aspetta(lambda: getattr(schede[0], "finito", False))
    picchi, clip = reg.leggi_livelli()
    assert np.allclose(picchi, [0.5, 1.0])
    assert list(clip) == [0, 1]
    reg.azzera_clip()
    assert list(reg.leggi_livelli()[1]) == [0, 0]
    reg.chiudi()


def test_interruzioni_contate():
    reg, schede = _reg(_segnale(4096), overflow_al_blocco=3)
    reg.apri(0, "Prova", [0, 1], 48000)
    assert _aspetta(lambda: getattr(schede[0], "finito", False))
    assert reg.dropout == 1
    reg.chiudi()


def test_scheda_scollegata_salva_il_file(tmp_path):
    reg, schede = _reg(_segnale(48000 * 20))
    reg.apri(0, "Prova", [0, 1], 48000)
    p = str(tmp_path / "s.wav")
    reg.avvia(p, "pcm24")
    time.sleep(0.2)
    schede[0].active = False                  # la scheda "sparisce"
    msg = reg.controlla()
    assert "fermato" in msg and "salvata" in msg
    assert not reg.registra and not reg.aperto
    assert wavlive.leggi_info(p)["frame"] > 0


def test_errore_apertura_non_lascia_niente_aperto():
    class Rotta(SchedaFinta):
        def start(self):
            raise RuntimeError("Error opening InputStream: Device unavailable [PaErrorCode -9985]")

    reg = registratore.Registratore(lambda **p: Rotta(_segnale(10), **p))
    try:
        reg.apri(0, "ASIO", [0, 1], 96000)
        assert False, "doveva dare errore"
    except RuntimeError:
        pass
    assert not reg.aperto


def test_messaggi_in_italiano():
    import dispositivi
    m = dispositivi.messaggio_errore(RuntimeError("Invalid sample rate [PaErrorCode -9997]"),
                                     "Windows WASAPI", 96000)
    assert "96 kHz" in m and "Windows" in m
    m = dispositivi.messaggio_errore(RuntimeError("Device unavailable [PaErrorCode -9985]"),
                                     "ASIO")
    assert "occupata" in m
    assert dispositivi.coppie_ingressi(4) == [("1-2", [0, 1]), ("3-4", [2, 3])]
    assert dispositivi.coppie_ingressi(1) == [("1 (mono)", [0])]


def test_pausa_e_ripresa_nello_stesso_file(tmp_path):
    seg = np.full((48000 * 30, 2), 0.5, dtype=np.float32)   # segnale costante
    reg, schede = _reg(seg)
    reg.apri(0, "Prova", [0, 1], 48000)
    p = str(tmp_path / "p.wav")
    reg.avvia(p, "float32")
    time.sleep(0.15)
    punto = reg.pausa()
    assert reg.in_pausa and punto > 0
    fermo = reg.stato_registrazione()[0]
    time.sleep(0.15)
    assert reg.stato_registrazione()[0] == fermo            # in pausa non scrive
    assert reg.leggi_livelli()[0] is not None                # ma i livelli vanno
    reg.riprendi()
    time.sleep(0.15)
    totale = reg.ferma()
    assert totale > fermo
    reg.chiudi()
    a, _ = wavlive.leggi(p)
    k = int(round(punto * 48000))
    n = int(registratore.DISSOLVENZA_S * 48000)
    # dissolvenza in uscita prima della pausa e in entrata dopo: niente salti
    assert abs(a[k - 1, 0]) < 0.01 and abs(a[k, 0]) < 0.01
    assert abs(a[k - n - 10, 0] - 0.5) < 1e-6 and abs(a[k + n + 10, 0] - 0.5) < 1e-6
    assert np.max(np.abs(np.diff(a[k - n - 5:k + n + 5, 0]))) < 0.01


def test_ferma_durante_la_pausa(tmp_path):
    reg, _ = _reg(_segnale(48000 * 30))
    reg.apri(0, "Prova", [0, 1], 48000)
    p = str(tmp_path / "f.wav")
    reg.avvia(p, "pcm24")
    time.sleep(0.1)
    reg.pausa()
    secondi = reg.ferma()
    assert not reg.registra and not reg.in_pausa
    assert wavlive.leggi_info(p)["frame"] == int(round(secondi * 48000))
    reg.chiudi()


def test_energia_per_il_bilanciamento():
    sr = 48000
    x = _segnale(sr * 2)
    x[:, 1] *= 10 ** (2.0 / 20)                       # destro più forte di 2 dB
    x[sr // 2:sr] = 0.0                               # una pausa: non conta
    schede = []

    def fabbrica(**p):
        s = SchedaFinta(x, **p)
        schede.append(s)
        return s

    r = registratore.Registratore(fabbrica)
    r.apri(0, "Prova", [0, 1], sr)
    fine = time.time() + 10
    while not getattr(schede[0], "finito", False) and time.time() < fine:
        time.sleep(0.01)
    e, n = r.leggi_energia()
    assert abs(n - int(sr * 1.5)) <= 256              # solo i blocchi con musica
    assert abs(10 * np.log10(e[1] / e[0]) - 2.0) < 0.05
    e, n = r.leggi_energia()                          # azzerata dalla lettura
    assert n == 0 and not e.any()
    r.chiudi()


def test_vu_bilanciamento():
    import vu
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    v = vu.Vu(2)
    assert v.differenza_db() is None
    v.aggiungi_energia(np.array([1.0, 2.0]), 100)
    v.aggiungi_energia(np.array([1.0, 2.0]), 100)
    assert abs(v.differenza_db() - 10 * np.log10(2)) < 1e-9 and v.frame_musica == 200
    v.azzera_massimi()
    assert v.differenza_db() is None
    v.imposta_canali(1)
    v.aggiungi_energia(np.array([1.0]), 10)
    assert v.differenza_db() is None
