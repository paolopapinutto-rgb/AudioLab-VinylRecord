"""Crea la guida PDF di VinylRecord (in italiano) con ReportLab.

Uso (dalla cartella del progetto):
    QT_QPA_PLATFORM=offscreen python strumenti/guida/immagini.py /tmp/guida_img
    python strumenti/guida/crea_guida.py /tmp/guida_img Guida_VinylRecord.pdf
"""

import io
import os
import re
import sys

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (CondPageBreak, 
    Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

QUI = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(QUI, "..", "..", "src")
sys.path.insert(0, SRC)

IMMAGINI = sys.argv[1] if len(sys.argv) > 1 else "/tmp/guida_img"
USCITA = sys.argv[2] if len(sys.argv) > 2 else "Guida_VinylRecord.pdf"

with open(os.path.join(SRC, "main.py"), encoding="utf-8") as f:
    VERSIONE = re.search(r'^VERSIONE = "([^"]+)"', f.read(), re.M).group(1)

# --- caratteri ---
FONT = "/usr/share/fonts/truetype/google-fonts/ofl/firasans/"
for nome, file in (("Fira", "FiraSans-Regular.ttf"), ("Fira-B", "FiraSans-SemiBold.ttf"),
                   ("Fira-I", "FiraSans-Italic.ttf"), ("Fira-Bl", "FiraSans-Bold.ttf")):
    pdfmetrics.registerFont(TTFont(nome, os.path.join(FONT, file)))
pdfmetrics.registerFontFamily("Fira", normal="Fira", bold="Fira-B", italic="Fira-I", boldItalic="Fira-B")

AZZURRO = colors.HexColor("#1a8cff")
ROSSO = colors.HexColor("#d9293a")
GRIGIO = colors.HexColor("#5b6570")
CHIARO = colors.HexColor("#eef3f9")

st = {
    "titolo": ParagraphStyle("titolo", fontName="Fira-Bl", fontSize=30, leading=36, alignment=TA_CENTER),
    "sotto": ParagraphStyle("sotto", fontName="Fira", fontSize=13, leading=18, alignment=TA_CENTER,
                            textColor=GRIGIO),
    "h1": ParagraphStyle("h1", fontName="Fira-Bl", fontSize=19, leading=24, spaceBefore=4, spaceAfter=8,
                         textColor=AZZURRO),
    "h2": ParagraphStyle("h2", fontName="Fira-B", fontSize=13, leading=17, spaceBefore=10, spaceAfter=4),
    "p": ParagraphStyle("p", fontName="Fira", fontSize=10.5, leading=15, spaceAfter=5),
    "pu": ParagraphStyle("pu", fontName="Fira", fontSize=10.5, leading=15, leftIndent=14, bulletIndent=3,
                         spaceAfter=3),
    "nota": ParagraphStyle("nota", fontName="Fira", fontSize=10, leading=14, textColor=colors.black,
                           backColor=CHIARO, borderPadding=(7, 9, 7, 9), spaceBefore=6, spaceAfter=10),
    "didascalia": ParagraphStyle("didascalia", fontName="Fira-I", fontSize=9, leading=12,
                                 textColor=GRIGIO, alignment=TA_CENTER, spaceAfter=10),
    "cella": ParagraphStyle("cella", fontName="Fira", fontSize=9.5, leading=13),
    "cella_b": ParagraphStyle("cella_b", fontName="Fira-B", fontSize=9.5, leading=13),
}

LARGH = A4[0] - 36 * mm


def P(t, s="p"):
    return Paragraph(t, st[s])


def punti(*voci):
    return [Paragraph(v, st["pu"], bulletText="•") for v in voci]


def nota(t):
    return Paragraph(t, st["nota"])


def immagine(nome, larghezza=LARGH, didascalia=None, ritaglio=None, semplice=False):
    p = os.path.join(IMMAGINI, nome)
    im = PILImage.open(p).convert("RGB")
    if ritaglio:
        im = im.crop(ritaglio)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=86, optimize=True)
    buf.seek(0)
    h = larghezza * im.height / im.width
    el = [Image(buf, width=larghezza, height=h)]
    if semplice:  # dentro una tabella: solo l'immagine
        return el[0]
    if didascalia:
        el.append(Paragraph(didascalia, st["didascalia"]))
    return KeepTogether(el)


def riquadro(nome, sezione):
    """Ritaglio di un riquadro della finestra (posizioni salvate da immagini.py)."""
    import json
    with open(os.path.join(IMMAGINI, "riquadri.json")) as f:
        return tuple(json.load(f)[nome][sezione])


def tabella(righe, colonne):
    dati = [[Paragraph(c, st["cella_b" if i == 0 else "cella"]) for c in r] for i, r in enumerate(righe)]
    t = Table(dati, colWidths=colonne)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), CHIARO),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#d6dde6")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def piede(canvas, doc):
    canvas.saveState()
    canvas.setFont("Fira", 8.5)
    canvas.setFillColor(GRIGIO)
    canvas.drawString(18 * mm, 10 * mm, "AudioLab · VinylRecord %s · Guida" % VERSIONE)
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, "pagina %d" % doc.page)
    canvas.restoreState()


def copertina(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(CHIARO)
    canvas.rect(0, 0, A4[0], A4[1], stroke=0, fill=1)
    canvas.restoreState()


def contenuto():
    s = []
    # --- copertina ---
    s.append(Spacer(1, 50 * mm))
    icona = os.path.join(SRC, "icona_256.png")
    if os.path.isfile(icona):
        s.append(Image(icona, width=42 * mm, height=42 * mm))
    s.append(Spacer(1, 10 * mm))
    s.append(P("VinylRecord", "titolo"))
    s.append(P("AudioLab · Guida all'uso · versione %s" % VERSIONE, "sotto"))
    s.append(Spacer(1, 14 * mm))
    s.append(P("Registrazione dei dischi in vinile, stabile e senza progetti da salvare: l'audio viene "
               "scritto sul disco mentre registri. Poi esporti il master e la copia CD.", "sotto"))
    s.append(PageBreak())

    # --- 1 ---
    s.append(P("1. In breve", "h1"))
    s.append(P("VinylRecord fa una cosa sola, ma la fa bene: registrare il giradischi nel computer con "
               "la massima qualità e senza sorprese. Non aggiunge effetti: il restauro (clic, crepitio, "
               "rombo) e il suono si fanno dopo con <b>AudioOptimizer</b>."))
    s.extend(punti(
        "<b>Driver ASIO</b> e <b>WASAPI esclusivo</b> su Windows, <b>Core Audio</b> su Mac.",
        "Registrazione in WAV <b>24 bit</b> o <b>32 bit float</b>, da 44,1 a 192 kHz.",
        "Il file viene scritto <b>mentre registri</b>: se il computer si spegne, l'audio resta.",
        "<b>Pausa</b>, <b>Scarta</b> e <b>bozze automatiche</b>: niente «salva progetto».",
        "<b>Esporta</b> il master e la <b>copia CD 16 bit / 44,1 kHz</b> con dither, in WAV, FLAC o AIFF, "
        "e l'<b>MP3 320 kbps</b>.",
        "Registra anche il <b>suono del computer</b> o di una <b>singola app</b>, su Windows e sul Mac "
        "(capitolo 7).",
    ))
    s.append(immagine("finestra.png", larghezza=LARGH * 0.82,
                      didascalia="La finestra di VinylRecord: ingresso, registrazione, livelli e bozze."))
    s.append(P("In alto a destra: <b>Aggiorna</b> controlla su GitHub se c'è una versione nuova e la "
               "installa (capitolo 2); <b>Informazioni</b> mostra versione e base, apre questa guida, e "
               "nella scheda <b>Impostazioni</b> permette di scegliere il tema (automatico, chiaro o scuro) "
               "e il controllo degli aggiornamenti all'avvio."))

    # --- 2 ---
    s.append(PageBreak())
    s.append(P("2. Installazione", "h1"))
    s.append(tabella([
        ["Sistema", "File da scaricare"],
        ["Windows 10/11 (64 bit)", "VinylRecord_Setup.exe (installatore) o VinylRecord_Windows.zip"],
        ["Mac Intel (macOS 10.15 Catalina o più recente)", "VinylRecord_Mac_Intel.dmg o .zip"],
        ["Mac con chip M1, M2, M3… (macOS 12.3 o più recente)", "VinylRecord_Mac_AppleSilicon.dmg o .zip"],
    ], [72 * mm, LARGH - 72 * mm]))
    s.append(P("I file sono nella pagina Releases del progetto su GitHub.", "p"))
    s.append(P("Windows", "h2"))
    s.extend(punti(
        "Avvia <b>VinylRecord_Setup.exe</b> e segui i passi: crea il collegamento nel menu Start (e, se "
        "vuoi, sul desktop) e non chiede la password di amministratore, perché installa nella cartella "
        "del tuo utente (così anche il pulsante Aggiorna può lavorare).",
        "Se compare «Windows ha protetto il PC»: <b>Ulteriori informazioni</b> → <b>Esegui comunque</b> "
        "(il programma non è firmato).",
        "Per toglierlo: Impostazioni → App → AudioLab VinylRecord → Disinstalla. Bozze e registrazioni "
        "in Documenti restano.",
        "In alternativa: estrai lo zip dove vuoi e avvia <b>VinylRecord.exe</b>.",
    ))
    s.append(P("Mac", "h2"))
    s.extend(punti(
        "Apri il file <b>.dmg</b> e trascina la cartella VinylRecord su <b>Applicazioni</b> (oppure "
        "estrai lo zip e sposta la cartella col Finder dove vuoi tenerla) <b>prima</b> di aprirla.",
        "La prima volta: tasto destro su VinylRecord.app → <b>Apri</b> → <b>Apri</b> (l'app non è firmata "
        "da Apple).",
        "Quando macOS chiede di usare il <b>microfono</b> rispondi <b>OK</b>: è il permesso per gli "
        "ingressi della scheda audio. Se rispondi di no la registrazione esce muta; si riattiva in "
        "Impostazioni di Sistema → Privacy e sicurezza → Microfono.",
        "Se macOS dice che l'app «è danneggiata»: apri il Terminale, scrivi "
        "<font name='Courier'>xattr -dr com.apple.quarantine </font>(con lo spazio finale), trascina "
        "nella finestra la cartella VinylRecord e premi Invio.",
    ))
    s.append(P("Aggiornare", "h2"))
    s.append(P("Premi <b>Aggiorna</b> in alto a destra: il programma controlla su GitHub se c'è una "
               "versione nuova e, se gli dici di sì, scarica e installa la cartella <b>app</b> (meno di "
               "1 MB), poi si riavvia. La versione di prima resta come <b>app_precedente</b>. Se nelle "
               "impostazioni è attivo il controllo all'avvio, quando c'è una novità il pulsante diventa "
               "«Aggiorna ●». Non si installa mai niente senza chiedertelo."))
    s.append(P("Il programma è fatto di due parti: la <b>base</b> (l'exe o l'app, con Python e le "
               "librerie) e la cartella <b>app</b> (il codice). In alto a destra leggi «versione … · base …». "
               "Se una versione nuova richiede una base più recente, Aggiorna te lo dice e ti dà il link "
               "al pacchetto completo da scaricare."))
    s.append(nota("Su Mac l'aggiornamento funziona solo se la cartella VinylRecord è stata spostata col "
                  "Finder prima del primo avvio; altrimenti macOS fa girare l'app da una copia in sola "
                  "lettura e Aggiorna spiega come sistemare."))

    # --- 3 ---
    s.append(PageBreak())
    s.append(P("3. Collegare il giradischi", "h1"))
    s.append(P("Il giradischi esce a livello <b>phono</b>, molto basso e con i bassi attenuati: prima della "
               "scheda audio serve un <b>preamplificatore phono (RIAA)</b>, che può essere separato, dentro "
               "il giradischi o nel mixer."))
    s.append(tabella([
        ["Collegamento", "Note"],
        ["Giradischi → pre phono", "Cavi corti. Collega anche il <b>filo di massa</b>, altrimenti ronza."],
        ["Pre phono → ingressi line della scheda", "Sinistro sull'ingresso 1, destro sul 2 (oppure 3-4…)."],
        ["Pre phono in modalità MM o MC", "Come la testina: quasi tutte le testine DJ e hi-fi sono MM."],
    ], [62 * mm, LARGH - 62 * mm]))
    s.append(nota("Se il giradischi ha il pre integrato (interruttore PHONO/LINE), mettilo su <b>LINE</b> e "
                  "collegalo direttamente alla scheda."))
    s.append(P("La testina", "h2"))
    s.extend(punti(
        "<b>Peso di lettura</b> come dice il costruttore (per esempio 2 g per una testina hi-fi, 3 g per "
        "una Concorde da DJ) e antiskating uguale al peso.",
        "<b>Viti della testina strette</b> e testina dritta: se si muove nel portatestina gli alti calano e "
        "un canale esce più basso dell'altro.",
        "<b>Sbalzo</b> corretto (sui Technics: 52 mm dalla punta alla flangia del portatestina).",
        "Contatti del portatestina puliti e ghiera ben stretta.",
        "Disco pulito: spazzola in carbonio prima di ogni lato.",
    ))

    # --- 4 ---
    s.append(P("4. Ingresso: sorgente, driver, scheda, frequenza, formato", "h1"))
    s.append(immagine("finestra.png", ritaglio=riquadro("finestra.png", "Ingresso"), larghezza=LARGH * 0.75,
                      didascalia="Il riquadro Ingresso."))
    s.append(tabella([
        ["Voce", "Cosa scegliere"],
        ["Sorgente", "<b>Scheda audio (ingressi)</b> per il giradischi e gli altri apparecchi collegati "
                     "alla scheda. Anche <b>Suono del computer</b> (sul Mac «Suono del Mac») e le singole "
                     "<b>app</b>: vedi capitolo 7."],
        ["Driver", "<b>ASIO</b> se la scheda ha il suo driver ASIO (è il più stabile). Altrimenti "
                   "<b>WASAPI</b> con «esclusivo» acceso. DirectSound e MME solo se gli altri non vanno. "
                   "Su Mac c'è solo Core Audio."],
        ["Scheda", "La scheda audio a cui è collegato il pre phono."],
        ["Ingressi", "La coppia dove arrivano sinistro e destro (1-2, 3-4…)."],
        ["Frequenza", "<b>96 kHz</b> è un ottimo compromesso. 44,1 o 48 kHz vanno bene se ti serve solo la "
                      "copia CD; 192 kHz occupa il doppio senza vantaggi udibili. Il programma mostra solo "
                      "le frequenze che la scheda accetta."],
        ["Formato", "<b>24 bit</b>: margine enorme, file più piccoli. <b>32 bit float</b>: nessun "
                    "taglio dentro il programma anche sopra 0 dB (ma la scheda in ingresso taglia "
                    "comunque se va in rosso)."],
    ], [26 * mm, LARGH - 26 * mm]))
    s.append(P("Quando l'ingresso è pronto compare la scritta verde «Ingresso aperto». Se qualcosa non va, "
               "il programma non si blocca: scrive in rosso il motivo e cosa fare; poi premi <b>Riprova</b>."))
    s.append(immagine("errore.png", ritaglio=riquadro("errore.png", "Ingresso"), larghezza=LARGH * 0.75,
                      didascalia="Esempio: la scheda è occupata da un altro programma."))

    # --- 5 ---
    s.append(PageBreak())
    s.append(P("5. Livelli", "h1"))
    s.append(immagine("registrazione.png", ritaglio=riquadro("registrazione.png", "Livelli"),
                      didascalia="Gli indicatori di livello, con il segno del picco e le spie CLIP."))
    s.extend(punti(
        "Le barre mostrano i <b>picchi</b> in dBFS: verde fino a −12, arancione fino a −3, rosso sopra.",
        "Il trattino nero è il <b>picco</b> più recente; sotto leggi il <b>picco massimo</b> dall'ultimo "
        "azzeramento.",
        "Le spie <b>CLIP</b> si accendono se il segnale arriva al fondo scala: quel pezzo è tagliato. "
        "Si spengono cliccandoci sopra o con <b>Azzera</b>.",
        "<b>Bilanciamento L/R</b>: la differenza di livello medio tra destro e sinistro, calcolata solo "
        "sulla musica (le pause non contano) da quando hai aperto l'ingresso o premuto <b>Azzera</b>. "
        "Lascia suonare un minuto di disco: sotto 0,2 dB i canali sono «uguali».",
    ))
    s.append(nota("<b>Livello giusto:</b> fai suonare il passaggio più forte del disco e regola il guadagno "
                  "della scheda (o del pre) perché i picchi stiano <b>tra −6 e −3 dB</b>. Meglio un po' più "
                  "bassi che in CLIP: con 24 bit il margine è enorme."))
    s.append(P("Se un canale è sempre più basso dell'altro di 1–2 dB anche su dischi diversi, controlla "
               "testina e contatti (capitolo 3); intanto puoi compensare con il guadagno del singolo "
               "ingresso sulla scheda, guardando la riga Bilanciamento L/R, oppure dopo, in Esporta, con "
               "<b>Bilancia i canali</b>."))

    # --- 6 ---
    s.append(P("6. Registrare", "h1"))
    s.append(immagine("pausa.png", ritaglio=riquadro("pausa.png", "Registrazione"), larghezza=LARGH * 0.55,
                      didascalia="Il riquadro Registrazione, in pausa."))
    s.extend(punti(
        "Scrivi un <b>nome</b> (facoltativo), per esempio «Artista - Album lato A». Senza nome la "
        "registrazione prende data e ora.",
        "Premi <b>Registra</b>, poi metti giù la puntina. Il cronometro conta, sotto vedi formato, "
        "dimensione del file e spazio libero sul disco.",
        "<b>Pausa</b> ferma la scrittura senza chiudere il file (i livelli continuano a muoversi); "
        "<b>Riprendi</b> continua nello stesso file. Ai punti di pausa c'è una dissolvenza di 10 ms che "
        "evita i clic.",
        "<b>Ferma</b> chiude il file: la registrazione è subito tra le bozze.",
        "<b>Scarta</b> ferma e sposta la registrazione nel cestino (dopo una conferma): si può ancora "
        "recuperare da lì.",
    ))
    s.append(nota("Mentre registri, il file è già sul disco e viene aggiornato più volte al secondo. Se il "
                  "programma si chiude o salta la corrente, al successivo avvio VinylRecord ripara il file e "
                  "ti dice cosa ha recuperato. Se la scheda si scollega, la registrazione si ferma e "
                  "quello che c'era resta salvato."))
    s.append(P("Se sotto il cronometro compaiono «interruzioni», il computer non ha fatto in tempo a leggere "
               "l'audio (driver o computer troppo occupato): chiudi gli altri programmi, usa ASIO o aumenta "
               "il buffer nel pannello della scheda."))

    # --- 7 ---
    s.append(PageBreak())
    s.append(P("7. Registrare dal computer", "h1"))
    s.append(P("Oltre al giradischi, VinylRecord può registrare quello che suona sul computer: una radio "
               "in streaming, un brano da YouTube, un'app di musica. Si sceglie nel menu <b>Sorgente</b> "
               "del riquadro Ingresso."))
    s.append(immagine("sorgente_app.png", ritaglio=riquadro("sorgente_app.png", "Ingresso"),
                      larghezza=LARGH * 0.75, didascalia="Sorgente: una singola app (Windows 11; sul Mac "
                                                            "è uguale)."))
    s.append(P("Su Windows", "h2"))
    s.append(tabella([
        ["Sorgente", "Cosa registra"],
        ["Suono del computer (tutto)", "Tutto quello che esce dagli altoparlanti o dalle cuffie "
                                       "predefiniti, notifiche comprese. Windows 10 e 11."],
        ["App: …", "Solo l'audio di quell'app (e dei suoi processi): notifiche, suoni di Windows e altre "
                   "app restano fuori. <b>Solo Windows 11.</b> Su Windows 10 il menu lo segnala."],
    ], [50 * mm, LARGH - 50 * mm]))
    s.extend(punti(
        "Nell'elenco compaiono le app che hanno l'audio aperto, su qualsiasi uscita (anche un cavo "
        "virtuale), prima quelle che stanno suonando; le altre hanno «(ferma)». Se un'app non c'è, falla "
        "partire e premi il pulsante con la freccia circolare accanto al menu, che aggiorna l'elenco.",
        "<b>Windows, Suono del computer:</b> nel menu <b>Scheda</b> scegli quale uscita registrare "
        "(altoparlanti, cuffie, oppure Cavo 1 e Cavo 2 di AudioLoopBack); l'uscita predefinita di Windows "
        "non cambia e la scelta resta per le volte dopo.",
        "<b>Windows, singola app:</b> il menu <b>Scheda</b> sceglie su quale uscita suona l'app "
        "(come Impostazioni → Audio → Mixer volume): per esempio Spotify su Cavo 1 mentre il resto "
        "esce dalle casse. La registrazione dell'app non si ferma. Il <b>Driver</b> resta sceglibile: "
        "scegliendo WASAPI o ASIO si torna alla scheda audio.",
        "La registrazione è digitale, senza passare da convertitori, alla frequenza dell'uscita (di solito "
        "48 kHz). Driver, scheda e frequenza non si scelgono.",
        "Il livello dipende dal volume dell'app (e, per «Suono del computer», anche da quello di Windows): "
        "tieni i picchi sotto 0 dB come al solito. Con 32 bit float non si taglia mai dentro il programma.",
        "Le pause del lettore diventano silenzio nel file, non pezzi mancanti.",
        "Pausa, Scarta, bozze ed Esporta funzionano come per il giradischi. Il programma ricorda l'app "
        "scelta per la volta dopo.",
    ))
    s.append(KeepTogether([P("Sul Mac", "h2"),
                           P("Sul Mac ci sono due modi. Il primo non installa niente; il secondo va "
                             "anche sui Mac più vecchi, Catalina compreso."),
                           tabella([
        ["Sorgente", "Cosa registra e cosa serve"],
        ["Suono del Mac (tutto)", "Tutto quello che esce dalle casse o dalle cuffie del Mac. Serve "
                                  "<b>macOS 14.2 (Sonoma) o più recente</b>; niente da installare."],
        ["App: …", "Solo l'audio di quell'app (Safari, Chrome, Musica, Spotify…), compresi i suoi processi "
                   "di aiuto. Stessi requisiti. Nell'elenco ci sono solo le app con l'icona nel Dock."],
        ["Suono del Mac con AudioLab Cavo", "Tutto il suono del Mac attraverso il cavo audio virtuale "
                                            "<b>AudioLab Cavo</b>. Va su qualsiasi macOS dalla 10.13, "
                                            "Catalina compreso; il cavo si installa una volta."],
    ], [50 * mm, LARGH - 50 * mm])]))
    s.extend(punti(
        "<b>Permesso:</b> la prima volta che usi «Suono del Mac» o un'app, macOS chiede se VinylRecord può "
        "registrare l'audio di sistema: rispondi <b>Consenti</b>. Se i livelli restano fermi con l'audio che "
        "suona: Impostazioni di Sistema → Privacy e sicurezza → <b>Registrazione schermo e audio di "
        "sistema</b> → attiva VinylRecord, poi premi la freccia circolare accanto a Sorgente.",
        "Il permesso è scritto dentro l'app: con le versioni scaricate prima della 0.3.7 il menu chiede di "
        "scaricare una volta il programma completo (.dmg); dopo, gli aggiornamenti tornano col pulsante "
        "Aggiorna.",
        "<b>Installare AudioLab Cavo:</b> Informazioni → Impostazioni → AudioLab Cavo → <b>Installa…</b>. "
        "macOS chiede la password di amministratore (il cavo è un driver di sistema, in "
        "/Library/Audio/Plug-Ins/HAL); l'audio del Mac si interrompe un attimo mentre Core Audio riparte. "
        "Per toglierlo: stesso posto, <b>Togli…</b>.",
        "<b>Come funziona il cavo:</b> scegliendo «Suono del Mac con AudioLab Cavo», VinylRecord mette come "
        "uscita del Mac «casse + AudioLab Cavo»: tu continui a sentire e intanto il cavo riporta lo stesso "
        "suono a VinylRecord, in digitale. Cambiando sorgente o chiudendo il programma l'uscita torna "
        "com'era (anche dopo una chiusura improvvisa, al successivo avvio).",
        "Con il cavo attivo i tasti del volume del Mac non agiscono: regola il volume dalle casse, dalla "
        "scheda o dall'app.",
        "<b>Scheda e Frequenza</b> con il suono del Mac o un'app: la Scheda è l'uscita del Mac (dove "
        "senti) e la Frequenza è quella dell'uscita; cambiandole in VinylRecord cambiano anche nel Mac. "
        "Una frequenza più alta della sorgente non aggiunge qualità: Spotify e YouTube sono a 44,1 o "
        "48 kHz.",
    ))
    s.append(nota("AudioLab Cavo è fatto dal codice di <b>BlackHole</b> di Existential Audio (GPL-3.0), "
                  "con nome e identificativi propri: non è BlackHole e può stare installato insieme a lui. "
                  "Il driver non è firmato da Apple: se dopo l'installazione non compare, riavvia il Mac e "
                  "guarda in Impostazioni di Sistema → Privacy e sicurezza se chiede di consentirlo."))
    s.append(P("Molti servizi di streaming non permettono, nelle loro condizioni d'uso, di registrare la "
               "musica: usa questa funzione per le cose tue o per uso personale."))

    # --- 8 ---
    s.append(PageBreak())
    s.append(P("8. Bozze", "h1"))
    s.append(immagine("bozze.png", ritaglio=riquadro("bozze.png", "Bozze"),
                      didascalia="L'elenco delle bozze."))
    s.append(P("Ogni registrazione è una <b>bozza</b>: una cartella in "
               "<b>Documenti/AudioLab VinylRecord/Bozze</b> con il file <b>registrazione.wav</b> e un piccolo "
               "file bozza.json (nome, data, formato, durata, punti di pausa). Non c'è niente da salvare: "
               "quando ti serve, la riapri dall'elenco."))
    s.append(tabella([
        ["Pulsante", "Cosa fa"],
        ["Cambia cartella…", "Sceglie dove tenere bozze ed esportazioni (per esempio un disco esterno)."],
        ["Apri cartella", "Apre la cartella della bozza scelta (anche con doppio clic sulla riga)."],
        ["Esporta…", "Crea i file finali (capitolo 9)."],
        ["Apri in AudioOptimizer", "Apre la registrazione in AudioOptimizer (dalla 1.8.1 già caricata) "
                                   "per togliere clic e crepitio, dividerla in brani e sistemare il "
                                   "suono. AudioOptimizer viene cercato da solo; se non lo trova, "
                                   "VinylRecord chiede dov'è e se lo ricorda (si cambia in "
                                   "Informazioni → Impostazioni)."],
        ["Sposta nel cestino", "Toglie la bozza dall'elenco; si recupera dal cestino."],
    ], [44 * mm, LARGH - 44 * mm]))
    s.append(P("Stati: <b>completa</b>, <b>in registrazione</b>, <b>recuperata dopo chiusura improvvisa</b>, "
               "<b>file rovinato</b> (raro: il WAV non si può leggere)."))

    # --- 9 ---
    s.append(CondPageBreak(110 * mm))
    s.append(P("9. Esportare", "h1"))
    s.append(immagine("esporta_fatto.png", larghezza=LARGH * 0.7,
                      didascalia="La finestra Esporta, a lavoro finito."))
    s.extend(punti(
        "<b>Master</b>: alla frequenza della registrazione, in <b>WAV</b>, <b>FLAC</b> o <b>AIFF</b>, "
        "24 bit o 32 bit float (il FLAC arriva a 24 bit). In WAV con il formato con cui hai registrato "
        "è una <b>copia identica</b>, bit per bit.",
        "<b>Copia CD</b>: 16 bit / 44,1 kHz, in WAV, FLAC o AIFF. Ricampionamento di alta qualità (piatto fino a circa 20 kHz, "
        "oltre 100 dB di attenuazione sopra 22,05 kHz) e <b>dither TPDF</b>, che evita la distorsione "
        "sulle parti piano e sulle sfumature.",
        "<b>MP3 320 kbps</b> (bitrate costante, 44,1 kHz) per telefono, chiavetta e auto. Nei FLAC e "
        "negli MP3 il nome della bozza diventa il titolo del brano.",
        "<b>Bilancia i canali</b>: se una testina o il cablaggio danno un canale più forte, premi "
        "<b>Misura</b>. Il programma confronta il livello medio di sinistro e destro sulla musica "
        "(le pause non contano), scrive la differenza e propone la correzione; con la spunta attiva "
        "il canale più forte viene abbassato nei file esportati. Puoi anche scegliere a mano il canale "
        "e i dB (fino a 6). La registrazione nella bozza non viene toccata e la scelta resta salvata "
        "nella bozza.",
        "I file vanno in <b>Documenti/AudioLab VinylRecord/Esportati</b> (o nella cartella che scegli) con il "
        "nome della bozza, per esempio «Artista - Album lato A - CD 16bit 44,1 kHz.wav».",
        "<b>Salvataggio automatico</b>: in Informazioni → Impostazioni puoi scegliere un formato (MP3 320 "
        "kbps, FLAC 24 bit o WAV CD) in cui ogni registrazione viene salvata da sola appena premi Stop, "
        "nella cartella Esportati. Con «Tieni solo il file salvato» la bozza va poi nel cestino. La bozza "
        "si scrive comunque mentre registri: è quella che protegge la registrazione se il computer si "
        "blocca.",
        "Barra di avanzamento e <b>Annulla</b>: un'esportazione annullata non lascia file a metà. Un lato "
        "di 20 minuti a 96 kHz richiede circa mezzo minuto.",
        "Se la registrazione è in 32 bit float con picchi sopra 0 dB, il programma avvisa quanti campioni "
        "sono stati tagliati nel 24 o 16 bit.",
    ))
    s.append(nota("Per togliere clic e crepitii, dividere i brani o sistemare il suono c'è "
                  "<b>AudioOptimizer</b>: dall'elenco delle bozze, <b>Apri in AudioOptimizer</b>."))

    # --- 10 ---
    s.append(PageBreak())
    s.append(P("10. Problemi e soluzioni", "h1"))
    s.append(tabella([
        ["Problema", "Cosa fare"],
        ["«La scheda è occupata»", "Chiudi Traktor, VirtualDJ, il pannello ASIO o altri programmi audio e "
                                   "premi Riprova."],
        ["«La scheda non accetta la frequenza»", "Scegline un'altra. Con WASAPI non esclusivo deve essere "
                                                 "uguale a quella impostata in Windows."],
        ["«Nessuna scheda con ingressi trovata»", "Collega o accendi la scheda e premi Riprova."],
        ["Spie CLIP accese", "Abbassa il guadagno della scheda o del pre e rifai il passaggio."],
        ["Ronzio", "Collega il filo di massa del giradischi al pre phono."],
        ["Suono debolissimo e senza bassi", "Manca il pre phono (RIAA) o è su LINE con una testina MM."],
        ["Un canale più basso", "Testina storta o viti lente, contatti sporchi, cavo; vedi capitoli 3 e 5."],
        ["Mac: registrazione muta", "Permesso Microfono negato (capitolo 2)."],
        ["Mac: «l'app è danneggiata»", "Comando xattr nel Terminale (capitolo 2)."],
        ["Interruzioni durante la registrazione", "Chiudi altri programmi, usa ASIO, aumenta il buffer "
                                                  "della scheda."],
        ["«Non riesco a catturare il suono del computer»", "Controlla che casse o cuffie siano "
                                                          "collegate e attive in Windows, poi Riprova."],
        ["L'app non è nell'elenco", "Fai partire l'audio nell'app e premi il pulsante con la freccia "
                                     "circolare accanto a Sorgente."],
        ["Mancano le app nel menu", "Serve Windows 11; su Windows 10 c'è solo «Suono del computer». Sul "
                                    "Mac serve macOS 14.2: sui Mac più vecchi usa AudioLab Cavo."],
        ["Mac: «Suono del Mac» grigio nel menu", "Accanto c'è scritto il motivo e cosa fare (macOS troppo "
                                                 "vecchio, app scaricata da sbloccare o da spostare in "
                                                 "Applicazioni, .dmg da riscaricare)."],
        ["Mac: livelli fermi con «Suono del Mac»", "Permesso «Registrazione schermo e audio di sistema» "
                                                   "(capitolo 7)."],
        ["Mac: livelli fermi con la scheda o il Cavo", "Permesso «Microfono»: Impostazioni di Sistema → "
                                                       "Privacy e sicurezza → Microfono → VinylRecord. "
                                                       "Se è spento il programma lo scrive in rosso."],
        ["Mac: AudioLab Cavo non compare", "Riavvia il Mac; guarda in Privacy e sicurezza se chiede di "
                                           "consentirlo; reinstallalo dalle Impostazioni."],
        ["Mac: dopo il cavo l'audio esce dal posto sbagliato", "Impostazioni di Sistema → Suono → Uscita: "
                                                               "scegli casse o cuffie."],
        ["Aggiorna non trova GitHub", "Controlla la connessione; oppure scarica VinylRecord_App.zip a "
                                      "mano dalla pagina Releases."],
    ], [58 * mm, LARGH - 58 * mm]))

    # --- 11 ---
    s.append(KeepTogether([P("11. Licenza e crediti", "h1"), P(
        "VinylRecord è software libero con licenza <b>GPL-3.0</b>: puoi usarlo, studiarlo, modificarlo e "
        "ridistribuirlo; chi distribuisce versioni modificate deve pubblicarne anche il codice.")]))
    s.append(P("Usa: Qt per Python / PySide6 (LGPL), NumPy e SciPy (BSD), sounddevice (MIT) con PortAudio "
               "(MIT), che su Windows include il supporto ASIO. ASIO è un marchio di Steinberg Media "
               "Technologies GmbH. La cattura dal computer usa le API audio di Windows (WASAPI) e, sul Mac, i "
               "«process tap» di Core Audio. AudioLab Cavo è fatto dal codice di BlackHole di Existential "
               "Audio Inc. (GPL-3.0, github.com/ExistentialAudio/BlackHole); BlackHole è un marchio di "
               "Existential Audio e AudioLab Cavo non è un suo prodotto."))
    s.append(P("Codice e versioni: <font color='#1a8cff'>github.com/paolopapinutto-rgb/AudioLab-VinylRecord"
               "</font>"))
    return s


doc = SimpleDocTemplate(USCITA, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                        topMargin=16 * mm, bottomMargin=18 * mm,
                        title="VinylRecord - Guida", author="AudioLab",
                        subject="Guida all'uso di VinylRecord %s" % VERSIONE)
doc.build(contenuto(), onFirstPage=copertina, onLaterPages=piede)
print("Guida creata:", USCITA, "(%d KB)" % (os.path.getsize(USCITA) // 1024))
