"""Prove dell'aggiornamento: lettura delle note, installazione dello zip, sicurezza."""

import os
import sys
import zipfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import aggiorna  # noqa: E402

NOTE = ("Ultima versione compilata dal ramo main: **App 0.2.4**, richiede **base 2** "
        "(commit abc1234, 17/12/2026 20:40).")


def _zip(p, versione="0.2.4", extra=None):
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("app/main.py", 'VERSIONE = "%s"\nBASE_MINIMA = 2\n' % versione)
        z.writestr("app/tema.py", "# tema\n")
        for nome, testo in (extra or {}).items():
            z.writestr(nome, testo)
    return str(p)


def test_note_e_versioni():
    assert aggiorna.leggi_note(NOTE) == ("0.2.4", 2)
    assert aggiorna.versione_tupla("0.2.10") > aggiorna.versione_tupla("0.2.9")
    with pytest.raises(aggiorna.ErroreAggiornamento):
        aggiorna.leggi_note("pagina senza versione")


def test_note_come_le_scrive_la_compilazione():
    script = os.path.join(os.path.dirname(__file__), "..", ".github", "scripts",
                          "pubblica_sviluppo.sh")
    with open(script, encoding="utf-8") as f:
        testo = f.read()
    modello = testo.split('NOTE="', 1)[1].split("\n", 1)[0]
    modello = modello.replace("$VERSIONE", "0.3").replace("$BASE_MINIMA", "2")
    assert aggiorna.leggi_note(modello) == ("0.3", 2)


def test_installa_e_tiene_la_precedente(tmp_path):
    prog = tmp_path / "VinylRecord"
    (prog / "app").mkdir(parents=True)
    (prog / "app" / "main.py").write_text('VERSIONE = "0.2.3"\n')
    v = aggiorna.installa_zip(_zip(tmp_path / "a.zip"), str(prog))
    assert v == "0.2.4"
    assert 'VERSIONE = "0.2.4"' in (prog / "app" / "main.py").read_text()
    assert 'VERSIONE = "0.2.3"' in (prog / "app_precedente" / "main.py").read_text()
    assert sorted(os.listdir(prog)) == ["app", "app_precedente"]   # niente cartelle temporanee


def test_zip_con_percorsi_pericolosi(tmp_path):
    prog = tmp_path / "VinylRecord"
    (prog / "app").mkdir(parents=True)
    for cattivo in ("../fuori.py", "altro/file.py"):
        z = _zip(tmp_path / "c.zip", extra={cattivo: "x"})
        with pytest.raises(aggiorna.ErroreAggiornamento):
            aggiorna.installa_zip(z, str(prog))
        assert not (tmp_path / "fuori.py").exists()
    assert os.listdir(prog / "app") == []


def test_cartella_traslocata():
    assert aggiorna.problema_cartella(None)
    assert aggiorna.traslocata("/private/var/folders/x/AppTranslocation/ABC/d")
    assert not aggiorna.traslocata("/Users/paolo/Applications/VinylRecord")
