"""Driver e schede audio: elenco, controlli e messaggi d'errore in italiano.

Su Windows si usa la versione di PortAudio con ASIO (inclusa in sounddevice):
va attivata con la variabile SD_ENABLE_ASIO prima di importare sounddevice.
"""

import os
import sys

os.environ.setdefault("SD_ENABLE_ASIO", "1")

FREQUENZE = (44100, 48000, 88200, 96000, 176400, 192000)

# ordine di preferenza dei driver e nome mostrato
DRIVER = (
    ("ASIO", "ASIO (consigliato)"),
    ("Windows WASAPI", "WASAPI"),
    ("Windows DirectSound", "DirectSound (compatibilità)"),
    ("MME", "MME (compatibilità)"),
    ("Core Audio", "Core Audio"),
    ("ALSA", "ALSA"),
    ("JACK Audio Connection Kit", "JACK"),
)

_sd = None
_errore_import = None


def sd():
    """Il modulo sounddevice, importato solo quando serve (None se manca)."""
    global _sd, _errore_import
    if _sd is None and _errore_import is None:
        try:
            import sounddevice
            _sd = sounddevice
        except Exception as e:  # libreria PortAudio mancante o rovinata
            _errore_import = e
    return _sd


def errore_libreria():
    sd()
    return _errore_import


def nome_driver(nome_hostapi):
    for n, mostrato in DRIVER:
        if n == nome_hostapi:
            return mostrato
    return nome_hostapi


def elenco_driver():
    """Driver presenti con almeno un ingresso: lista di (indice_hostapi, nome, nome_mostrato)."""
    m = sd()
    if m is None:
        return []
    try:
        apis = m.query_hostapis()
        schede = m.query_devices()
    except Exception:
        return []
    trovati = []
    for i, api in enumerate(apis):
        if any(schede[d]["max_input_channels"] > 0 for d in api["devices"]):
            trovati.append((i, api["name"], nome_driver(api["name"])))
    ordine = {n: k for k, (n, _) in enumerate(DRIVER)}
    trovati.sort(key=lambda t: ordine.get(t[1], 99))
    return trovati


def elenco_schede(indice_hostapi):
    """Schede con ingressi per un driver: lista di dict (indice, nome, ingressi, frequenza)."""
    m = sd()
    if m is None:
        return []
    try:
        api = m.query_hostapis(indice_hostapi)
        out = []
        for d in api["devices"]:
            info = m.query_devices(d)
            if info["max_input_channels"] > 0:
                out.append({"indice": d, "nome": info["name"],
                            "ingressi": int(info["max_input_channels"]),
                            "frequenza": int(info["default_samplerate"] or 0)})
        return out
    except Exception:
        return []


def coppie_ingressi(n_ingressi):
    """Scelte degli ingressi: lista di (testo, [canali da 0])."""
    if n_ingressi <= 1:
        return [("1 (mono)", [0])]
    coppie = [("%d-%d" % (i + 1, i + 2), [i, i + 1]) for i in range(0, n_ingressi - 1, 2)]
    return coppie


def impostazioni_driver(nome_hostapi, canali, esclusivo=True):
    """Impostazioni particolari del driver (extra_settings) e numero di canali da aprire.

    ASIO: si aprono solo i due ingressi scelti (channel_selectors).
    Altri driver: si aprono i primi canali fino a quelli scelti e si tengono
    solo quelli scelti (vedi `colonne`)."""
    m = sd()
    if nome_hostapi == "ASIO" and m is not None:
        return m.AsioSettings(channel_selectors=list(canali)), len(canali), list(range(len(canali)))
    extra = None
    if nome_hostapi == "Windows WASAPI" and m is not None:
        extra = m.WasapiSettings(exclusive=bool(esclusivo))
    n = max(canali) + 1
    return extra, n, list(canali)


def frequenze_possibili(indice, nome_hostapi, canali, esclusivo=True):
    """Frequenze che la scheda accetta con queste impostazioni."""
    m = sd()
    if m is None:
        return []
    ok = []
    for f in FREQUENZE:
        try:
            extra, n, _ = impostazioni_driver(nome_hostapi, canali, esclusivo)
            m.check_input_settings(device=indice, channels=n, dtype="float32",
                                   samplerate=f, extra_settings=extra)
            ok.append(f)
        except Exception:
            pass
    return ok


def messaggio_errore(errore, nome_hostapi="", frequenza=None):
    """Spiega in italiano perché l'ingresso non si apre, con un consiglio."""
    t = str(errore)
    b = t.lower()
    if "sample rate" in b or "samplerate" in b or "-9997" in b:
        msg = "La scheda non accetta la frequenza %s." % (
            ("%g kHz" % (frequenza / 1000.0)) if frequenza else "scelta")
        if nome_hostapi == "Windows WASAPI":
            msg += (" Con WASAPI non esclusivo la frequenza deve essere uguale a quella "
                    "impostata in Windows (Impostazioni audio → Proprietà della scheda).")
        else:
            msg += " Scegline un'altra."
    elif "unavailable" in b or "busy" in b or "in use" in b or "-9985" in b:
        msg = ("La scheda è occupata da un altro programma (per esempio Traktor, VirtualDJ "
               "o il pannello della scheda). Chiudilo e premi Riprova.")
    elif "invalid device" in b or "-9996" in b or "device not found" in b:
        msg = "La scheda non si trova più: è scollegata o spenta? Ricollegala e premi Riprova."
    elif "channel" in b or "-9998" in b:
        msg = "La scheda non ha gli ingressi scelti. Scegli un'altra coppia di ingressi."
    elif "host error" in b or "-9999" in b:
        msg = "Il driver ha dato un errore."
        if nome_hostapi == "ASIO":
            msg += (" Con ASIO succede se un altro programma usa la scheda o se il pannello "
                    "ASIO è aperto. Chiudi gli altri programmi audio e premi Riprova, "
                    "oppure prova WASAPI.")
        elif nome_hostapi == "Windows WASAPI":
            msg += " Prova a togliere «esclusivo» oppure usa ASIO."
    else:
        msg = "L'ingresso non si apre."
        if nome_hostapi == "ASIO":
            msg += " Prova WASAPI."
    return "%s\n(dettaglio: %s)" % (msg, t.strip() or errore.__class__.__name__)


def piattaforma_windows():
    return sys.platform == "win32"
