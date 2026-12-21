"""Prove della sorgente «Suono del computer» con un finto vr_cattura."""

import os
import sys
import time

import numpy as np
import pytest

QUI = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(QUI, "..", "src"))
import cattura  # noqa: E402
import registratore  # noqa: E402
import wavlive  # noqa: E402

FINTO = os.path.join(QUI, "cattura_finta.py")


@pytest.fixture
def finto(monkeypatch):
    monkeypatch.setattr(cattura, "_comando", lambda *a: [sys.executable, FINTO] + list(a))
    monkeypatch.setattr(cattura, "_SENZA_FINESTRA", 0)


def test_info(finto):
    i = cattura.info()
    assert i["ok"] and i["rate"] == 48000 and i["dispositivo"] == "Altoparlanti finti"


def test_errore_leggibile(monkeypatch):
    monkeypatch.setattr(cattura, "_comando", lambda *a: [sys.executable, FINTO, "rotto"])
    i = cattura.info()
    assert not i["ok"] and "uscita" in i["errore"]
    s = cattura.StreamCattura(callback=lambda *a: None)
    with pytest.raises(RuntimeError, match="uscita"):
        s.start()
    assert not s.active


def test_registra_il_suono_del_computer(finto, tmp_path):
    reg = registratore.Registratore()
    reg.apri(None, "Suono del computer", [0, 1], 48000, fabbrica=cattura.StreamCattura)
    p = str(tmp_path / "s.wav")
    reg.avvia(p, "float32")
    fine = time.time() + 10          # i computer di prova lenti fanno partire tardi il finto
    while reg.stato_registrazione()[0] < 0.3 and time.time() < fine:
        time.sleep(0.05)
    picchi, clip = reg.leggi_livelli()
    assert np.allclose(picchi, 0.5, atol=0.01) and list(clip) == [0, 0]
    secondi = reg.ferma()
    reg.chiudi()
    assert secondi >= 0.3
    a, sr = wavlive.leggi(p)
    assert sr == 48000 and a.shape[1] == 2
    assert abs(np.sqrt(2) * a[:, 0].std() - 0.5) < 0.01


def test_cattura_che_si_ferma(finto):
    reg = registratore.Registratore()
    reg.apri(None, "Suono del computer", [0, 1], 48000, fabbrica=cattura.StreamCattura)
    reg.stream.p.kill()                     # vr_cattura chiuso di colpo
    reg.stream.p.wait()
    time.sleep(0.2)
    msg = reg.controlla()
    assert msg and "fermato" in msg
    assert not reg.aperto


def test_sessioni(finto):
    s = cattura.sessioni()
    assert s["ok"] and s["per_app"]
    assert [a["nome"] for a in s["app"]] == ["Spotify", "Google Chrome"]   # prima quelle attive


def test_registra_una_sola_app(finto, tmp_path):
    reg = registratore.Registratore()
    reg.apri(None, "Suono del computer", [0, 1], 48000, fabbrica=cattura.fabbrica_app(4242))
    assert reg.stream.comando == ("app", "4242")
    p = str(tmp_path / "a.wav")
    reg.avvia(p, "pcm24")
    fine = time.time() + 10
    while reg.stato_registrazione()[0] < 0.3 and time.time() < fine:
        time.sleep(0.05)
    reg.ferma()
    reg.chiudi()
    a, _ = wavlive.leggi(p)
    assert abs(np.sqrt(2) * a[:, 0].std() - 0.25) < 0.01


def test_app_che_non_si_apre(finto):
    reg = registratore.Registratore()
    with pytest.raises(RuntimeError, match="non trovata"):
        reg.apri(None, "Suono del computer", [0, 1], 48000, fabbrica=cattura.fabbrica_app(1))
    assert not reg.aperto


def test_comando_cavo():
    c = cattura.comando_cavo(True, "/Applications/Vinyl Record/app/AudioLabCavo.driver.zip")
    assert c.startswith("mkdir -p '/Library/Audio/Plug-Ins/HAL' && rm -rf ")
    assert "ditto -x -k '/Applications/Vinyl Record/app/AudioLabCavo.driver.zip'" in c
    assert "( /usr/bin/xattr" in c and c.endswith("; killall -9 coreaudiod || true")
    t = cattura.comando_cavo(False)
    assert t == ("rm -rf '/Library/Audio/Plug-Ins/HAL/AudioLabCavo.driver' ; "
                 "killall -9 coreaudiod || true")
    assert cattura._q("l'app") == "'l'\\''app'"
