"""Prove della scrittura WAV in diretta: formati, lettura con il modulo wave,
riparazione dopo una chiusura improvvisa, limite dei 4 GB."""

import os
import sys
import wave

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import wavlive  # noqa: E402

SR = 96000


def _tono(secondi=1.0, ampiezza=0.5):
    t = np.arange(int(SR * secondi)) / SR
    return np.stack([ampiezza * np.sin(2 * np.pi * 440 * t),
                     ampiezza * np.sin(2 * np.pi * 1000 * t)], axis=1).astype(np.float32)


def _scrivi(p, a, formato, blocco=480):
    w = wavlive.WavLive(str(p), SR, 2, formato)
    for k in range(0, len(a), blocco):
        assert w.scrivi(a[k:k + blocco])
    return w


def test_24bit_leggibile_da_wave(tmp_path):
    a = _tono()
    p = tmp_path / "a.wav"
    _scrivi(p, a, "pcm24").chiudi()
    with wave.open(str(p)) as w:
        assert w.getnchannels() == 2
        assert w.getsampwidth() == 3
        assert w.getframerate() == SR
        assert w.getnframes() == len(a)
    b, sr = wavlive.leggi(str(p))
    assert sr == SR
    assert np.max(np.abs(b - a)) < 1.0 / 8388608 + 1e-9


def test_32bit_float_identico(tmp_path):
    a = _tono() * 1.5   # sopra 0 dBFS: in float non si taglia
    p = tmp_path / "f.wav"
    _scrivi(p, a, "float32").chiudi()
    info = wavlive.leggi_info(str(p))
    assert info["formato"] == "float32" and info["frame"] == len(a)
    b, _ = wavlive.leggi(str(p))
    assert np.array_equal(b, a)


def test_24bit_taglia_sopra_fondo_scala(tmp_path):
    a = np.array([[1.5, -1.5], [1.0, -1.0]], dtype=np.float32)
    p = tmp_path / "c.wav"
    _scrivi(p, a, "pcm24").chiudi()
    b, _ = wavlive.leggi(str(p))
    assert b[0, 0] < 1.0 and b[0, 1] == -1.0


def test_file_leggibile_anche_senza_chiudere(tmp_path, monkeypatch):
    monkeypatch.setattr(wavlive, "_OGNI_INTESTAZIONE", 0.0)
    a = _tono(0.5)
    p = tmp_path / "aperto.wav"
    w = _scrivi(p, a, "pcm24")
    w.f.flush()
    # il programma "muore" qui: niente chiudi()
    info = wavlive.leggi_info(str(p))
    assert info["frame"] == len(a)
    w.f.close()


def test_riparazione_dopo_crash(tmp_path):
    for formato in wavlive.FORMATI:
        a = _tono(0.7)
        p = tmp_path / ("crash_%s.wav" % formato)
        w = _scrivi(p, a, formato)
        w.f.flush()
        w.f.close()            # intestazione forse vecchia: si rovina apposta
        with open(p, "r+b") as f:
            f.seek(4)
            f.write(b"\0\0\0\0")
            f.seek(wavlive.leggi_info(str(p))["offset_dati"] - 4)
            f.write(b"\0\0\0\0")
            f.seek(0, 2)
            f.write(b"\1\2")    # mezzo campione finito sul disco
        assert wavlive.ripara(str(p)) == len(a)
        b, _ = wavlive.leggi(str(p))
        assert len(b) == len(a)
        with open(p, "rb") as f:
            dati = f.read()
        assert int.from_bytes(dati[4:8], "little") == len(dati) - 8


def test_limite_4gb(tmp_path, monkeypatch):
    monkeypatch.setattr(wavlive, "LIMITE_DATI", 6 * 1000)
    p = tmp_path / "limite.wav"
    w = wavlive.WavLive(str(p), SR, 2, "pcm24")
    blocco = np.zeros((500, 2), dtype=np.float32)
    assert w.scrivi(blocco)          # 3000 byte
    assert w.scrivi(blocco)          # 6000 byte
    assert not w.scrivi(blocco)      # oltre il limite: non scritto
    w.chiudi()
    assert wavlive.leggi_info(str(p))["frame"] == 1000
