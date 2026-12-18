"""Prove del collegamento con AudioOptimizer."""

import os
import stat
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import audiooptimizer  # noqa: E402


def _finto_ao(cartella):
    """Un AudioOptimizer finto (exe su Windows/Linux, .app su Mac) che scrive gli
    argomenti ricevuti. Restituisce (eseguibile, percorso da scegliere)."""
    os.makedirs(cartella, exist_ok=True)
    if sys.platform == "darwin":
        scelto = os.path.join(cartella, "AudioOptimizer.app")
        dentro = os.path.join(scelto, "Contents", "MacOS")
        os.makedirs(dentro)
        p = os.path.join(dentro, "AudioOptimizer")
    else:
        p = scelto = os.path.join(cartella, "AudioOptimizer.exe")
    with open(p, "w") as f:
        f.write('#!/bin/sh\necho "$@" > "%s"\n' % os.path.join(cartella, "argomenti.txt"))
    os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
    return os.path.normpath(p), scelto


def test_trova_accanto_a_vinylrecord(tmp_path, monkeypatch):
    monkeypatch.setattr(audiooptimizer.os.path, "expanduser", lambda p: str(tmp_path / "casa"))
    vr = tmp_path / "Programmi" / "VinylRecord"
    vr.mkdir(parents=True)
    assert audiooptimizer.trova(None, str(vr)) is None
    exe, _ = _finto_ao(str(tmp_path / "Programmi" / "AudioOptimizer"))
    assert audiooptimizer.trova(None, str(vr)) == exe


def test_trova_in_documenti_e_salvato(tmp_path, monkeypatch):
    casa = tmp_path / "casa"
    monkeypatch.setattr(audiooptimizer.os.path, "expanduser", lambda p: str(casa))
    exe, _ = _finto_ao(str(casa / "Documents" / "AudioLab" / "AudioOptimizer"))
    assert audiooptimizer.trova() == exe                 # un livello più in giù
    altro, scelto = _finto_ao(str(tmp_path / "altrove"))
    assert audiooptimizer.trova(scelto) == altro         # quello scelto dall'utente vince
    assert audiooptimizer.trova(str(tmp_path / "altrove")) == altro   # anche la cartella
    assert audiooptimizer._eseguibile(str(tmp_path / "niente")) is None


@pytest.mark.skipif(sys.platform == "win32", reason="il finto AudioOptimizer è uno script sh")
def test_apri_passa_il_file(tmp_path):
    exe, _ = _finto_ao(str(tmp_path / "AO"))
    audiooptimizer.apri(exe, "/percorso/registrazione.wav")
    risultato = tmp_path / "AO" / "argomenti.txt"
    fine = time.time() + 5
    while not risultato.exists() and time.time() < fine:
        time.sleep(0.05)
    assert risultato.read_text().strip() == "/percorso/registrazione.wav"
