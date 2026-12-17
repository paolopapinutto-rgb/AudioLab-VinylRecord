"""Prove dell'avvio (base): cartella app, copia interna, base troppo vecchia, app rovinata."""

import os
import shutil
import subprocess
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
SRC = os.path.join(RADICE, "src")
BASE = os.path.join(RADICE, "base")


def _avvia(cartella_programma, tmp_path):
    """Esegue avvio.py come se l'exe fosse in `cartella_programma`."""
    risultato = str(tmp_path / "versione.txt")
    codice = (
        "import sys; sys.path[:0] = [%r, %r]\n"
        "import avvio\n"
        "avvio._cartella_programma = lambda: %r\n"
        "sys.argv = ['avvio', '--versione', %r]\n"
        "avvio.avvia()\n" % (BASE, SRC, cartella_programma, risultato)
    )
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    r = subprocess.run([sys.executable, "-c", codice], capture_output=True, text=True,
                       env=env, cwd=str(tmp_path))
    assert r.returncode == 0, r.stderr
    with open(risultato, encoding="utf-8") as f:
        return dict(riga.split(" ", 1) for riga in f.read().strip().splitlines())


def _app(tmp_path, modifica=None):
    prog = tmp_path / "programma"
    app = prog / "app"
    app.mkdir(parents=True)
    for n in os.listdir(SRC):
        if n.endswith((".py", ".png", ".pdf")):
            shutil.copy(os.path.join(SRC, n), app / n)
    testo = (app / "main.py").read_text(encoding="utf-8")
    testo = testo.replace('VERSIONE = "', 'VERSIONE = "prova-', 1)
    if modifica:
        testo = modifica(testo)
    (app / "main.py").write_text(testo, encoding="utf-8")
    return str(prog)


def test_senza_cartella_app_usa_la_copia_interna(tmp_path):
    v = _avvia(str(tmp_path), tmp_path)
    assert v["origine"] == "interna"
    assert not v["app"].startswith("prova-")


def test_usa_la_cartella_app(tmp_path):
    v = _avvia(_app(tmp_path), tmp_path)
    assert v["origine"] == "cartella app"
    assert v["app"].startswith("prova-")


def test_base_troppo_vecchia(tmp_path):
    import re
    prog = _app(tmp_path, lambda t: re.sub(r"^BASE_MINIMA = \d+", "BASE_MINIMA = 99", t, flags=re.M))
    v = _avvia(prog, tmp_path)
    assert v["origine"] == "interna"
    assert "base 99" in v["avviso"]


def test_app_rovinata(tmp_path):
    prog = _app(tmp_path)
    with open(os.path.join(prog, "app", "bozze.py"), "a", encoding="utf-8") as f:
        f.write("\nimport modulo_che_non_esiste\n")
    v = _avvia(prog, tmp_path)
    assert v["origine"] == "interna"
    assert "modulo_che_non_esiste" in v["avviso"]
