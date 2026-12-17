"""Prove delle bozze: creazione, elenco, recupero dopo chiusura improvvisa."""

import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import bozze  # noqa: E402
import wavlive  # noqa: E402


def test_nuova_e_elenco(tmp_path):
    b1 = bozze.nuova(str(tmp_path), "Pink Floyd: Animals / lato A?", 96000, "pcm24", 2)
    b2 = bozze.nuova(str(tmp_path), "", 44100, "float32", 2)
    assert os.path.isdir(b1.cartella)
    nome_cartella = os.path.basename(b1.cartella)
    for c in ':/?':
        assert c not in nome_cartella
    assert b1.nome == "Pink Floyd: Animals / lato A?"
    el = bozze.elenco(str(tmp_path))
    assert {b.cartella for b in el} == {b1.cartella, b2.cartella}
    assert all(b.stato == "in_corso" for b in el)


def test_recupero(tmp_path):
    b = bozze.nuova(str(tmp_path), "lato B", 48000, "pcm24", 2)
    w = wavlive.WavLive(b.wav, 48000, 2, "pcm24")
    w.scrivi(np.zeros((48000 * 2, 2), dtype=np.float32))
    w.f.flush()
    w.f.close()                         # chiusura improvvisa
    with open(b.wav, "r+b") as f:       # intestazione mai aggiornata
        f.seek(4)
        f.write(b"\0\0\0\0")
    rec = bozze.recupera_interrotte(str(tmp_path))
    assert len(rec) == 1
    b2 = bozze.apri(b.cartella)
    assert b2.stato == "recuperata"
    assert abs(b2.dati["durata"] - 2.0) < 0.01
    # una seconda volta non c'è più niente da recuperare
    assert bozze.recupera_interrotte(str(tmp_path)) == []


def test_bozza_senza_wav_segnata_rovinata(tmp_path):
    b = bozze.nuova(str(tmp_path), "vuota", 48000, "pcm24", 2)
    assert bozze.recupera_interrotte(str(tmp_path)) == []
    assert bozze.apri(b.cartella).stato == "rovinata"


def test_testi():
    assert bozze.durata_testo(3725.4) == "1:02:05"
    assert bozze.formato_testo({"frequenza": 44100, "formato": "pcm24"}) == "24 bit · 44,1 kHz"
    assert bozze.formato_testo({"frequenza": 96000, "formato": "float32"}) == \
        "32 bit float · 96 kHz"
