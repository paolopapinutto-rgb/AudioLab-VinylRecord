"""Collegamento con AudioLab - AudioOptimizer: trova il programma sul computer e
gli apre una registrazione (restauro, divisione in brani, suono).

AudioOptimizer apre direttamente il file passato all'avvio dalla versione 1.8.1;
le versioni precedenti si aprono senza file.
"""

import glob
import os
import subprocess
import sys

NOME = "AudioOptimizer"


def _eseguibile(percorso):
    """Da un percorso scelto (exe, .app o cartella) all'eseguibile da lanciare, o None."""
    if not percorso:
        return None
    p = os.path.normpath(percorso)
    if sys.platform == "darwin":
        if p.endswith(".app"):
            p = os.path.join(p, "Contents", "MacOS", NOME)
        elif os.path.isdir(p):
            p = os.path.join(p, NOME + ".app", "Contents", "MacOS", NOME)
    elif os.path.isdir(p):
        p = os.path.join(p, NOME + ".exe")
    return p if os.path.isfile(p) else None


def candidati(cartella_programma=None):
    """Posti dove di solito si estrae AudioOptimizer."""
    casa = os.path.expanduser("~")
    basi = []
    if cartella_programma:
        basi.append(os.path.dirname(os.path.normpath(cartella_programma)))   # accanto a VinylRecord
    for n in ("Documents", "Documenti", "Desktop", "Scrivania", "Downloads", "Applications"):
        basi.append(os.path.join(casa, n))
    if sys.platform == "darwin":
        basi.append("/Applications")
        nomi = [NOME + ".app", os.path.join(NOME, NOME + ".app"),
                os.path.join("AudioLab " + NOME, NOME + ".app")]
    else:
        for var in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
            if os.environ.get(var):
                basi.append(os.environ[var] if var != "LOCALAPPDATA"
                            else os.path.join(os.environ[var], "Programs"))
        nomi = [os.path.join(NOME, NOME + ".exe"), NOME + ".exe",
                os.path.join("AudioLab " + NOME, NOME + ".exe")]
    visti = set()
    for b in basi:
        for n in nomi:
            p = os.path.join(b, n)
            if p not in visti:
                visti.add(p)
                yield p
        # anche un livello più in giù (per esempio Documenti/AudioLab/AudioOptimizer)
        for n in nomi:
            for p in glob.glob(os.path.join(glob.escape(b), "*", n)):
                if p not in visti:
                    visti.add(p)
                    yield p


def trova(salvato=None, cartella_programma=None):
    """Eseguibile di AudioOptimizer, o None se non c'è."""
    e = _eseguibile(salvato)
    if e:
        return e
    for c in candidati(cartella_programma):
        e = _eseguibile(c)
        if e:
            return e
    return None


def apri(eseguibile, file_audio=None):
    """Avvia AudioOptimizer (staccato da VinylRecord) con il file da trattare."""
    argomenti = [eseguibile] + ([file_audio] if file_audio else [])
    cartella = os.path.dirname(eseguibile)
    if sys.platform == "win32":
        flag = 0x00000008 | 0x00000200        # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(argomenti, cwd=cartella, creationflags=flag, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(argomenti, cwd=cartella, start_new_session=True, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
