"""Aggiornamento dell'app dalla pagina "Versione di sviluppo" su GitHub.

Si controlla quando l'utente preme "Aggiorna" (e, se attivo nelle impostazioni,
in silenzio all'avvio). Se c'è una versione più nuova compatibile con la base
installata, si scarica VinylRecord_App.zip e si sostituisce la cartella `app`
(quella vecchia resta come `app_precedente`).
"""

import json
import os
import re
import shutil
import sys
import tempfile
import urllib.request
import zipfile

URL_API = ("https://api.github.com/repos/paolopapinutto-rgb/AudioLab-VinylRecord/"
           "releases/tags/sviluppo")
URL_PAGINA = "https://github.com/paolopapinutto-rgb/AudioLab-VinylRecord/releases/tag/sviluppo"
NOME_ZIP = "VinylRecord_App.zip"


class ErroreAggiornamento(Exception):
    pass


def versione_tupla(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v)))


def cartella_programma():
    """Cartella che contiene l'exe (Windows) o VinylRecord.app (Mac); None se dal sorgente."""
    if not getattr(sys, "frozen", False):
        return None
    exe = os.path.abspath(sys.executable)
    parti = exe.split(os.sep)
    for i in range(len(parti) - 1, 0, -1):
        if parti[i].endswith(".app") and parti[i + 1:i + 3] == ["Contents", "MacOS"]:
            return os.sep.join(parti[:i]) or os.sep
    return os.path.dirname(exe)


def traslocata(cartella):
    """True se macOS fa girare l'app da una copia temporanea in sola lettura (App Translocation)."""
    return bool(cartella) and "AppTranslocation" in str(cartella).replace("\\", "/").split("/")


TESTO_TRASLOCATA = (
    "macOS sta facendo partire VinylRecord da una copia temporanea in sola lettura "
    "(«App Translocation»): succede alle app scaricate da internet aperte direttamente "
    "dalla cartella in cui sono state estratte. Per questo l'aggiornamento non si può installare.\n\n"
    "Per sistemarlo, una volta sola:\n"
    "1. Chiudi VinylRecord.\n"
    "2. Con il Finder sposta la cartella VinylRecord dove vuoi tenerla (Applicazioni o Documenti).\n"
    "3. Nel Terminale scrivi  xattr -dr com.apple.quarantine  (con uno spazio alla fine), trascina "
    "dentro la cartella VinylRecord e premi Invio.\n"
    "4. Riapri VinylRecord.app da lì e premi di nuovo Aggiorna.")


def problema_cartella(cartella):
    """Testo che spiega perché nella cartella del programma non si può installare, o None se si può."""
    if not cartella or not os.path.isdir(cartella):
        return "Cartella del programma non trovata."
    if traslocata(cartella):
        return TESTO_TRASLOCATA
    if not os.access(cartella, os.W_OK):
        return ("Non ho il permesso di scrivere nella cartella del programma:\n%s\n\n"
                "Sposta la cartella VinylRecord in una cartella tua (per esempio Documenti) "
                "e riprova." % cartella)
    return None


def _contesto_ssl():
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _scarica_curl(url, tempo):
    """Mac: il curl di sistema usa i certificati di macOS (il Python dentro l'app
    non ne ha). Restituisce i byte scaricati o solleva ErroreAggiornamento."""
    import subprocess
    try:
        r = subprocess.run(["/usr/bin/curl", "-fsSL", "--max-time", str(int(tempo)),
                            "-H", "User-Agent: VinylRecord",
                            "-H", "Accept: application/vnd.github+json", url],
                           capture_output=True, timeout=tempo + 10)
    except Exception as e:
        raise ErroreAggiornamento("Non riesco a collegarmi a GitHub:\n%s" % e)
    if r.returncode != 0:
        raise ErroreAggiornamento("Non riesco a collegarmi a GitHub:\n%s" %
                                  (r.stderr.decode("utf-8", "replace").strip() or r.returncode))
    return r.stdout


def _scarica(url, tempo=20):
    req = urllib.request.Request(url, headers={"User-Agent": "VinylRecord",
                                               "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=tempo, context=_contesto_ssl()) as r:
            return r.read()
    except Exception as e:
        if sys.platform == "darwin" and os.path.exists("/usr/bin/curl"):
            return _scarica_curl(url, tempo)
        raise ErroreAggiornamento("Non riesco a collegarmi a GitHub:\n%s" % e)


def leggi_note(testo):
    """Dalle note della pagina: (versione app, base minima)."""
    m = re.search(r"App ([0-9][0-9.]*)\*\*, richiede \*\*base (\d+)", testo or "")
    if not m:
        raise ErroreAggiornamento("Non riesco a leggere la versione sulla pagina di GitHub.")
    return m.group(1), int(m.group(2))


def controlla():
    """Restituisce dict(versione, base_minima, url_zip)."""
    dati = json.loads(_scarica(URL_API).decode("utf-8"))
    versione, base = leggi_note(dati.get("body", ""))
    url = None
    for a in dati.get("assets", []):
        if a.get("name") == NOME_ZIP:
            url = a.get("browser_download_url")
    if not url:
        raise ErroreAggiornamento("Sulla pagina manca %s." % NOME_ZIP)
    return {"versione": versione, "base_minima": base, "url_zip": url}


def _versione_nello_zip(z):
    try:
        testo = z.read("app/main.py").decode("utf-8")
    except KeyError:
        raise ErroreAggiornamento("Lo zip scaricato non contiene app/main.py.")
    m = re.search(r'^VERSIONE = "([^"]+)"', testo, re.M)
    return m.group(1) if m else "?"


def installa_zip(percorso_zip, cartella):
    """Estrae lo zip (che contiene la cartella app/) dentro `cartella`. Restituisce la versione."""
    problema = problema_cartella(cartella)
    if problema:
        raise ErroreAggiornamento(problema)
    with zipfile.ZipFile(percorso_zip) as z:
        versione = _versione_nello_zip(z)
        for nome in z.namelist():
            n = nome.replace("\\", "/")
            if n.startswith("/") or ".." in n.split("/") or not n.startswith("app/"):
                raise ErroreAggiornamento("Lo zip contiene percorsi non validi.")
        temp = tempfile.mkdtemp(prefix="aggiorna_", dir=cartella)
        try:
            z.extractall(temp)
            nuova = os.path.join(temp, "app")
            app = os.path.join(cartella, "app")
            vecchia = os.path.join(cartella, "app_precedente")
            if os.path.isdir(vecchia):
                shutil.rmtree(vecchia)
            if os.path.isdir(app):
                os.rename(app, vecchia)
            try:
                os.rename(nuova, app)
            except OSError:
                if os.path.isdir(vecchia) and not os.path.isdir(app):
                    os.rename(vecchia, app)  # si rimette quella di prima
                raise
        finally:
            shutil.rmtree(temp, ignore_errors=True)
    return versione


def scarica_e_installa(url_zip, cartella):
    dati = _scarica(url_zip, tempo=60)
    fd, percorso = tempfile.mkstemp(suffix=".zip")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(dati)
        return installa_zip(percorso, cartella)
    finally:
        try:
            os.remove(percorso)
        except OSError:
            pass
