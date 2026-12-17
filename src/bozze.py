"""Bozze: ogni registrazione è una cartella con il WAV e un piccolo file
bozza.json (data, nome, formato, durata, stato).

Niente "progetto" da salvare: il WAV è già sul disco mentre si registra e la
bozza si riapre quando si vuole. Stati possibili:
- "in_corso": registrazione in corso (o programma chiuso di colpo)
- "completa": registrazione fermata normalmente
- "recuperata": era rimasta "in_corso" dopo una chiusura improvvisa; il WAV è
  stato riparato all'avvio successivo
"""

import datetime
import json
import os
import re

import wavlive

FILE_JSON = "bozza.json"
FILE_WAV = "registrazione.wav"


def cartella_predefinita():
    """Documenti/AudioLab VinylRecord."""
    casa = os.path.expanduser("~")
    for nome in ("Documents", "Documenti"):
        d = os.path.join(casa, nome)
        if os.path.isdir(d):
            return os.path.join(d, "AudioLab VinylRecord")
    return os.path.join(casa, "AudioLab VinylRecord")


def _pulisci_nome(nome):
    nome = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", nome or "")
    nome = re.sub(r"\s+", " ", nome).strip(" .")
    return nome[:80]


class Bozza:
    def __init__(self, cartella, dati):
        self.cartella = cartella
        self.dati = dati

    @property
    def wav(self):
        return os.path.join(self.cartella, FILE_WAV)

    @property
    def nome(self):
        return self.dati.get("nome", "")

    @property
    def stato(self):
        return self.dati.get("stato", "")

    def salva(self):
        tmp = os.path.join(self.cartella, FILE_JSON + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.dati, f, ensure_ascii=False, indent=2)
        os.replace(tmp, os.path.join(self.cartella, FILE_JSON))

    def aggiorna(self, **campi):
        self.dati.update(campi)
        self.salva()


def cartella_bozze(radice):
    return os.path.join(radice, "Bozze")


def nuova(radice, nome, frequenza, formato, canali, scheda="", driver=""):
    """Crea la cartella della bozza e il suo bozza.json (stato in_corso)."""
    ora = datetime.datetime.now()
    base = ora.strftime("%Y-%m-%d %H.%M.%S")
    pulito = _pulisci_nome(nome)
    cartella = os.path.join(cartella_bozze(radice), base + (" - " + pulito if pulito else ""))
    k = 2
    finale = cartella
    while os.path.exists(finale):
        finale = "%s (%d)" % (cartella, k)
        k += 1
    os.makedirs(finale)
    b = Bozza(finale, {
        "programma": "AudioLab - VinylRecord",
        "versione_bozza": 1,
        "nome": (nome or "").strip(),
        "creata": ora.isoformat(timespec="seconds"),
        "frequenza": int(frequenza),
        "formato": formato,
        "canali": int(canali),
        "scheda": scheda,
        "driver": driver,
        "durata": 0.0,
        "stato": "in_corso",
    })
    b.salva()
    return b


def apri(cartella):
    with open(os.path.join(cartella, FILE_JSON), encoding="utf-8") as f:
        return Bozza(cartella, json.load(f))


def elenco(radice):
    """Tutte le bozze, dalla più recente."""
    d = cartella_bozze(radice)
    out = []
    if not os.path.isdir(d):
        return out
    for n in os.listdir(d):
        c = os.path.join(d, n)
        if os.path.isfile(os.path.join(c, FILE_JSON)):
            try:
                out.append(apri(c))
            except (OSError, ValueError):
                pass
    out.sort(key=lambda b: b.dati.get("creata", ""), reverse=True)
    return out


def recupera_interrotte(radice, esclusa=None):
    """Ripara le bozze rimaste "in_corso" (programma chiuso di colpo).
    Restituisce la lista delle bozze recuperate."""
    recuperate = []
    for b in elenco(radice):
        if b.stato != "in_corso" or (esclusa and os.path.samefile(b.cartella, esclusa)):
            continue
        try:
            frame = wavlive.ripara(b.wav)
            b.aggiorna(stato="recuperata", durata=round(frame / float(b.dati["frequenza"]), 2))
            recuperate.append(b)
        except (OSError, ValueError):
            b.aggiorna(stato="rovinata")
    return recuperate


def durata_testo(secondi):
    s = int(round(secondi or 0))
    return "%d:%02d:%02d" % (s // 3600, (s // 60) % 60, s % 60)


def formato_testo(dati):
    f = dati.get("frequenza", 0)
    fmt = wavlive.FORMATI.get(dati.get("formato"), (0, 0, dati.get("formato", "")))[2]
    return "%s · %s kHz" % (fmt, ("%g" % (f / 1000.0)).replace(".", ","))


STATI = {
    "in_corso": "in registrazione",
    "completa": "completa",
    "recuperata": "recuperata dopo chiusura improvvisa",
    "rovinata": "file rovinato",
}
