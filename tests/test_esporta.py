"""Prove dell'esportazione: copia identica, ricampionamento a blocchi uguale a
quello sul file intero, qualità del filtro, dither, annullamento."""

import os
import sys

import numpy as np
from scipy import signal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import bozze  # noqa: E402
import esporta  # noqa: E402
import wavlive  # noqa: E402


def _wav(p, x, sr, formato="float32"):
    w = wavlive.WavLive(str(p), sr, x.shape[1], formato)
    w.scrivi(x)
    w.chiudi()
    return str(p)


def _toni(sr, secondi, freq=(1000.0, 30000.0), ampiezza=0.5):
    t = np.arange(int(sr * secondi)) / sr
    return np.stack([ampiezza * np.sin(2 * np.pi * f * t) for f in freq], axis=1).astype(np.float32)


def test_master_stesso_formato_copia_identica(tmp_path):
    src = _wav(tmp_path / "r.wav", _toni(96000, 0.5), 96000, "pcm24")
    out = str(tmp_path / "m.wav")
    r = esporta.esporta(src, out, "pcm24")
    assert r["copia"]
    with open(src, "rb") as a, open(out, "rb") as b:
        assert a.read() == b.read()


def test_master_float_in_24bit(tmp_path):
    x = _toni(48000, 0.5)
    x[100, 0] = 1.3        # sopra 0 dBFS: in 24 bit si taglia
    src = _wav(tmp_path / "r.wav", x, 48000)
    out = str(tmp_path / "m.wav")
    r = esporta.esporta(src, out, "pcm24")
    assert not r["copia"] and r["tagliati"] == 1
    y, sr = wavlive.leggi(out)
    assert sr == 48000 and len(y) == len(x)
    assert wavlive.leggi_info(out)["formato"] == "pcm24"


def test_a_blocchi_come_sul_file_intero(tmp_path, monkeypatch):
    monkeypatch.setattr(esporta, "BLOCCO", 5000)
    rng = np.random.default_rng(3)
    x = (0.3 * rng.standard_normal((96000 * 2 + 1234, 2))).astype(np.float32)
    src = _wav(tmp_path / "r.wav", x, 96000)
    out = str(tmp_path / "cd.wav")
    esporta.esporta(src, out, "float32", 44100)
    y, sr = wavlive.leggi(out)
    p, q = esporta.rapporto(96000, 44100)
    atteso = signal.resample_poly(x.astype(np.float64), p, q, axis=0,
                                  window=esporta.filtro(96000, 44100))
    assert sr == 44100 and len(y) == len(atteso)
    assert np.max(np.abs(y - atteso)) < 1e-6


def test_qualita_ricampionamento(tmp_path):
    for sr in (48000, 96000, 192000):
        src = _wav(tmp_path / ("r%d.wav" % sr), _toni(sr, 2.0, (1000.0, 23000.0)), sr)
        out = str(tmp_path / ("cd%d.wav" % sr))
        esporta.esporta(src, out, "float32", 44100)
        y, _ = wavlive.leggi(out)
        mezzo = y[22050:-22050]
        ampiezza = np.sqrt(2) * mezzo[:, 0].std()
        assert abs(20 * np.log10(ampiezza / 0.5)) < 0.01           # 1 kHz intatto
        assert 20 * np.log10(np.abs(mezzo[:, 1]).max() / 0.5) < -95  # 23 kHz (sopra i 22,05 kHz) sparito


def test_copia_cd_con_dither(tmp_path):
    silenzio = np.zeros((96000, 2), dtype=np.float32)
    src = _wav(tmp_path / "r.wav", silenzio, 96000, "pcm24")
    out = str(tmp_path / "cd.wav")
    esporta.esporta(src, out, "pcm16", 44100, dither=True, seme=7)
    info = wavlive.leggi_info(out)
    assert info["formato"] == "pcm16" and info["rate"] == 44100
    y, _ = wavlive.leggi(out)
    valori = np.unique(np.rint(y * 32768))
    assert set(valori) <= {-1.0, 0.0, 1.0} and len(valori) == 3   # rumore di 1 LSB


def test_annullamento_non_lascia_file(tmp_path, monkeypatch):
    monkeypatch.setattr(esporta, "BLOCCO", 3200)
    src = _wav(tmp_path / "r.wav", _toni(96000, 1.0), 96000)
    out = str(tmp_path / "cd.wav")
    try:
        esporta.esporta(src, out, "pcm16", 44100, True, annullato=lambda: True)
        assert False, "doveva annullare"
    except esporta.Annullato:
        pass
    assert os.listdir(tmp_path) == ["r.wav"]


def test_nomi(tmp_path):
    b = bozze.nuova(str(tmp_path), "Artista - Album lato A", 96000, "pcm24", 2)
    lav = esporta.lavori(b, str(tmp_path / "out"), "float32", True)
    nomi = [os.path.basename(x["percorso"]) for x in lav]
    assert nomi == ["Artista - Album lato A - master 32bit float 96 kHz.wav",
                    "Artista - Album lato A - CD 16bit 44,1 kHz.wav"]
    (tmp_path / "x.wav").write_bytes(b"")
    assert esporta.nome_libero(str(tmp_path / "x.wav")).endswith("x (2).wav")
