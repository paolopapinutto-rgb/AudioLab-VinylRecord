"""AudioLab - VinylRecord: registrazione dei dischi in vinile.

Passo 1: scelta di driver (ASIO / WASAPI) e scheda, indicatori di livello con
spia di clip, registrazione in WAV 24 bit o 32 bit float scritta sul disco
mentre si registra, bozze automatiche (niente "salva progetto").
Passo 2: esportazione del master e della copia CD 16 bit / 44,1 kHz con dither.
Informazioni (guida PDF, tema) e Aggiorna (scarica la cartella app da GitHub).
Sorgenti «Suono del computer» e «singola app» su Windows (vr_cattura.exe).
Collegamento con AudioOptimizer: apre la bozza scelta per restauro e divisione.
Esporta anche in FLAC, AIFF e MP3 320 kbps (soundfile / libsndfile, base 3).
Pausa (stesso file, dissolvenza di 10 ms contro i clic) e Scarta (nel cestino).
"""

import os
import shutil
import sys
import threading

os.environ.setdefault("SD_ENABLE_ASIO", "1")  # prima di importare sounddevice

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal  # noqa: E402
from PySide6.QtGui import QDesktopServices, QGuiApplication, QIcon  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame,
    QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox,
    QPushButton, QScrollArea, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import aggiorna  # noqa: E402
import audiooptimizer  # noqa: E402
import bozze  # noqa: E402
import cattura  # noqa: E402
import dispositivi  # noqa: E402
import esporta  # noqa: E402
import finestra_esporta  # noqa: E402
import finestra_info  # noqa: E402
import impostazioni  # noqa: E402
import registratore  # noqa: E402
import tema  # noqa: E402
import wavlive  # noqa: E402
from vu import Vu  # noqa: E402

NOME_APP = "AudioLab - VinylRecord"
VERSIONE = "0.5.0"
BASE_MINIMA = 3  # versione minima della base (exe) necessaria a questo codice

SPAZIO_MINIMO = 2 * 1024 ** 3   # sotto i 2 GB liberi si avvisa prima di registrare


def _gb(byte):
    if byte >= 1024 ** 3:
        return ("%.2f GB" % (byte / 1024.0 ** 3)).replace(".", ",")
    return ("%.0f MB" % (byte / 1024.0 ** 2))


def _db_testo(db):
    if db <= -59.9:
        return "—"
    return ("%.1f dB" % db).replace(".", ",").replace("-", "−")


def _khz(f):
    return ("%g kHz" % (f / 1000.0)).replace(".", ",")


class Lavoro(QObject):
    """Esegue una funzione in un thread separato; il risultato arriva con un segnale."""

    finito = Signal(object)
    errore = Signal(str)

    def __init__(self, funzione, *args):
        super().__init__()
        self.funzione, self.args = funzione, args

    def avvia(self):
        import threading
        threading.Thread(target=self._gira, daemon=True).start()

    def _gira(self):
        try:
            r = self.funzione(*self.args)
        except Exception as e:  # mostrato all'utente
            self.errore.emit(str(e))
        else:
            self.finito.emit(r)


def _scheda(titolo):
    riquadro = QFrame()
    riquadro.setObjectName("scheda")
    lay = QVBoxLayout(riquadro)
    lay.setContentsMargins(18, 14, 18, 16)
    lay.setSpacing(10)
    if titolo:
        t = QLabel(titolo)
        t.setObjectName("sezione")
        lay.addWidget(t)
    return riquadro, lay


def _etichetta(testo):
    e = QLabel(testo)
    e.setObjectName("etichetta")
    return e


class Finestra(QMainWindow):
    def __init__(self, imp=None, reg=None):
        super().__init__()
        self.imp = imp or impostazioni.Impostazioni()
        self.reg = reg or registratore.Registratore()
        self.bozza = None             # bozza in registrazione
        self._riavvia = False
        self.lavoro_aggiorna = None
        self._caricamento = False     # True mentre si riempiono gli elenchi
        self.setWindowTitle(NOME_APP)
        schermo = QGuiApplication.primaryScreen()
        alto = schermo.availableGeometry().height() if schermo else 900
        self.resize(960, max(560, min(900, alto - 40)))
        self._costruisci()

        self.timer_livelli = QTimer(self)
        self.timer_livelli.timeout.connect(self._aggiorna_livelli)
        self.timer_livelli.start(33)
        self.timer_stato = QTimer(self)
        self.timer_stato.timeout.connect(self._aggiorna_stato)
        self.timer_stato.start(250)

        self._recupera_all_avvio()
        cattura.ripristina_uscita()     # Mac: uscita di prima, se una cattura col Cavo si è interrotta
        self.riempi_driver()
        self.aggiorna_bozze()
        if self.imp.get("controlla_aggiornamenti") and aggiorna.cartella_programma():
            QTimer.singleShot(2500, self._controllo_silenzioso)

    def showEvent(self, ev):
        super().showEvent(ev)
        if sys.platform == "darwin" and not getattr(self, "_larghezza_fatta", False):
            self._larghezza_fatta = True
            self._adatta_larghezza()

    def _adatta_larghezza(self):
        """Larghezza minima = quella che serve al contenuto (sul Mac i caratteri sono più
        larghi che su Windows): senza, al primo avvio Qt faceva scorrere il contenuto di
        lato e il bordo sinistro restava tagliato. Solo sul Mac: su Windows va già bene."""
        radice = self.scorrimento.widget()
        radice.adjustSize()
        serve = (radice.minimumSizeHint().width()
                 + self.scorrimento.verticalScrollBar().sizeHint().width() + 2
                 + self.width() - self.scorrimento.viewport().width()
                 - (self.scorrimento.verticalScrollBar().width()
                    if self.scorrimento.verticalScrollBar().isVisible() else 0))
        schermo = self.screen() or QGuiApplication.primaryScreen()
        massimo = schermo.availableGeometry().width() - 20 if schermo else 1900
        serve = min(serve, massimo)
        self.setMinimumWidth(serve)
        if self.width() < serve:
            self.resize(serve, self.height())
        self.scorrimento.horizontalScrollBar().setValue(0)

    # ------------------------------------------------------------ interfaccia
    def _costruisci(self):
        radice = QWidget()
        radice.setObjectName("radice")
        # tutto dentro un'area scorrevole: sugli schermi bassi (768 pixel) la finestra
        # può essere più piccola del contenuto, che scorre invece di schiacciarsi
        self.scorrimento = QScrollArea()
        self.scorrimento.setObjectName("radice")
        self.scorrimento.setWidgetResizable(True)
        self.scorrimento.setFrameShape(QFrame.NoFrame)
        # la finestra si allarga quanto il contenuto (vedi _adatta_larghezza); la barra
        # orizzontale compare solo se lo schermo è più stretto, così non resta mai un
        # pezzo nascosto a sinistra
        self.scorrimento.setHorizontalScrollBarPolicy(
            Qt.ScrollBarAsNeeded if sys.platform == "darwin" else Qt.ScrollBarAlwaysOff)
        self.scorrimento.setWidget(radice)
        self.setCentralWidget(self.scorrimento)
        v = QVBoxLayout(radice)
        v.setContentsMargins(22, 16, 22, 18)
        v.setSpacing(14)

        # intestazione
        testa = QHBoxLayout()
        nomi = QVBoxLayout()
        nomi.setSpacing(0)
        s = QLabel("AUDIOLAB")
        s.setObjectName("sottotitolo")
        t = QLabel("VinylRecord")
        t.setObjectName("titolo")
        nomi.addWidget(s)
        nomi.addWidget(t)
        testa.addLayout(nomi)
        testa.addStretch(1)
        base = os.environ.get("VINYLRECORD_BASE", "")
        self.lbl_versione = QLabel("versione %s%s" % (VERSIONE, " · base " + base if base else ""))
        self.lbl_versione.setObjectName("etichetta")
        lato = QVBoxLayout()
        lato.setSpacing(6)
        lato.addWidget(self.lbl_versione, 0, Qt.AlignRight)
        pulsanti = QHBoxLayout()
        pulsanti.setSpacing(8)
        self.btn_aggiorna = QPushButton("Aggiorna")
        self.btn_aggiorna.setObjectName("piccolo")
        self.btn_aggiorna.setToolTip("Controlla se c'è una versione nuova e la installa")
        self.btn_aggiorna.clicked.connect(self.controlla_aggiornamenti)
        pulsanti.addWidget(self.btn_aggiorna)
        self.btn_info = QPushButton("ⓘ  Informazioni")
        self.btn_info.setObjectName("piccolo")
        self.btn_info.setToolTip("Versione, guida PDF, crediti e impostazioni")
        self.btn_info.clicked.connect(lambda: self.mostra_info())
        pulsanti.addWidget(self.btn_info)
        lato.addLayout(pulsanti)
        testa.addLayout(lato)
        v.addLayout(testa)

        riga = QHBoxLayout()
        riga.setSpacing(14)
        riga.addWidget(self._crea_ingresso(), 3)
        riga.addWidget(self._crea_registrazione(), 2)
        v.addLayout(riga)
        v.addWidget(self._crea_livelli())
        v.addWidget(self._crea_bozze(), 1)

    def _crea_ingresso(self):
        riquadro, lay = _scheda("Ingresso")
        g = QGridLayout()
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(8)
        self.cb_driver = QComboBox()
        self.cb_scheda = QComboBox()
        self.cb_ingressi = QComboBox()
        self.cb_frequenza = QComboBox()
        for cb in (self.cb_driver, self.cb_scheda):
            cb.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(18)
        self.cb_sorgente = QComboBox()
        self.cb_sorgente.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.cb_sorgente.setToolTip("Scheda audio: giradischi e altri apparecchi collegati agli "
                                    "ingressi.\nSuono del computer: quello che esce dagli "
                                    "altoparlanti o dalle cuffie predefiniti.\nApp: solo "
                                    "l'audio di quell'app (Windows 11).")
        self._app = {}
        self.btn_app = QPushButton("↻")
        self.btn_app.setObjectName("piccolo")
        self.btn_app.setToolTip("Aggiorna l'elenco delle app che stanno usando l'audio")
        self.btn_app.setVisible(cattura.disponibile())
        self.btn_app.clicked.connect(self.aggiorna_sorgenti)
        self.riempi_sorgenti(self.imp.get("sorgente"))
        riga_sorgente = QHBoxLayout()
        riga_sorgente.setSpacing(6)
        riga_sorgente.addWidget(self.cb_sorgente, 1)
        riga_sorgente.addWidget(self.btn_app)
        g.addWidget(_etichetta("Sorgente"), 0, 0)
        g.addLayout(riga_sorgente, 0, 1, 1, 3)
        g.addWidget(_etichetta("Driver"), 1, 0)
        g.addWidget(self.cb_driver, 1, 1, 1, 3)
        g.addWidget(_etichetta("Scheda"), 2, 0)
        g.addWidget(self.cb_scheda, 2, 1, 1, 3)
        g.addWidget(_etichetta("Ingressi"), 3, 0)
        g.addWidget(self.cb_ingressi, 3, 1)
        g.addWidget(_etichetta("Frequenza"), 3, 2)
        g.addWidget(self.cb_frequenza, 3, 3)

        g.addWidget(_etichetta("Formato"), 4, 0)
        seg = QHBoxLayout()
        seg.setSpacing(0)
        self.gruppo_formato = QButtonGroup(self)
        self.btn_formato = {}
        for k, (chiave, testo) in enumerate((("pcm24", "24 bit"), ("float32", "32 bit float"))):
            b = QPushButton(testo)
            b.setCheckable(True)
            b.setObjectName("segmento")
            b.setStyleSheet("border-top-left-radius: 8px; border-bottom-left-radius: 8px;"
                            if k == 0 else
                            "border-top-right-radius: 8px; border-bottom-right-radius: 8px;")
            self.gruppo_formato.addButton(b)
            self.btn_formato[chiave] = b
            seg.addWidget(b)
        seg.addStretch(1)
        g.addLayout(seg, 4, 1, 1, 3)
        lay.addLayout(g)
        # i menu non si schiacciano mai (con un messaggio lungo sotto, Qt toglieva
        # altezza ai menu invece di allungare il riquadro)
        for w in (self.cb_sorgente, self.cb_driver, self.cb_scheda, self.cb_ingressi,
                  self.cb_frequenza, *self.btn_formato.values()):
            w.setMinimumHeight(w.sizeHint().height())
        f = self.imp.get("formato")
        self.btn_formato.get(f, self.btn_formato["pcm24"]).setChecked(True)
        self.gruppo_formato.buttonClicked.connect(self._formato_cambiato)

        sotto = QHBoxLayout()
        self.chk_esclusivo = QCheckBox("WASAPI esclusivo (consigliato)")
        self.chk_esclusivo.setChecked(self.imp.get("esclusivo"))
        self.chk_esclusivo.setToolTip("Il programma usa la scheda da solo, senza il mixer di "
                                      "Windows: niente ricampionamenti né effetti di sistema.")
        sotto.addWidget(self.chk_esclusivo)
        sotto.addStretch(1)
        self.btn_riprova = QPushButton("Riprova")
        self.btn_riprova.setObjectName("piccolo")
        self.btn_riprova.setToolTip("Rilegge le schede e riapre l'ingresso")
        sotto.addWidget(self.btn_riprova)
        lay.addLayout(sotto)

        self.lbl_ingresso = QLabel("")
        self.lbl_ingresso.setWordWrap(True)
        self.lbl_ingresso.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.lbl_ingresso)
        lay.addStretch(1)

        self.cb_driver.currentIndexChanged.connect(lambda *_: self._cambio("driver"))
        self.cb_scheda.currentIndexChanged.connect(lambda *_: self._cambio("scheda"))
        self.cb_ingressi.currentIndexChanged.connect(lambda *_: self._cambio("ingressi"))
        self.cb_frequenza.currentIndexChanged.connect(lambda *_: self._cambio("frequenza"))
        self.chk_esclusivo.toggled.connect(self._esclusivo_cambiato)
        self.btn_riprova.clicked.connect(self.riempi_driver)
        self.cb_sorgente.currentIndexChanged.connect(lambda *_: self._cambio_sorgente())
        self._info_sistema = None
        return riquadro

    def _crea_registrazione(self):
        riquadro, lay = _scheda("Registrazione")
        self.ed_nome = QLineEdit()
        self.ed_nome.setPlaceholderText("Nome (facoltativo), es. Artista - Album lato A")
        self.ed_nome.setMaxLength(120)
        lay.addWidget(self.ed_nome)
        self.lbl_cronometro = QLabel("0:00:00")
        self.lbl_cronometro.setObjectName("cronometro")
        self.lbl_cronometro.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.lbl_cronometro)
        self.btn_rec = QPushButton("●  Registra")
        self.btn_rec.setObjectName("rec")
        self.btn_rec.setCheckable(True)
        self.btn_rec.setEnabled(False)
        self.btn_rec.clicked.connect(self._premuto_rec)
        lay.addWidget(self.btn_rec, 0, Qt.AlignHCenter)
        riga = QHBoxLayout()
        riga.addStretch(1)
        self.btn_pausa = QPushButton("❚❚  Pausa")
        self.btn_pausa.setObjectName("piccolo")
        self.btn_pausa.setCheckable(True)
        self.btn_pausa.setToolTip("Ferma la scrittura senza chiudere il file: riprendendo, "
                                  "la registrazione continua nello stesso file")
        self.btn_pausa.clicked.connect(self._premuto_pausa)
        riga.addWidget(self.btn_pausa)
        self.btn_scarta = QPushButton("🗑  Scarta")
        self.btn_scarta.setObjectName("piccolo")
        self.btn_scarta.setToolTip("Ferma e sposta questa registrazione nel cestino")
        self.btn_scarta.clicked.connect(self.scarta_registrazione)
        riga.addWidget(self.btn_scarta)
        riga.addStretch(1)
        lay.addLayout(riga)
        self._mostra_pausa_scarta(False)
        self.lbl_info = QLabel("")
        self.lbl_info.setObjectName("etichetta")
        self.lbl_info.setAlignment(Qt.AlignCenter)
        self.lbl_info.setWordWrap(True)
        lay.addWidget(self.lbl_info)
        lay.addStretch(1)
        return riquadro

    def _crea_livelli(self):
        riquadro, lay = _scheda("Livelli")
        self.vu = Vu(2)
        self.vu.clip_azzerati.connect(self._clip_azzerati)
        lay.addWidget(self.vu)
        riga = QHBoxLayout()
        self.lbl_massimi = QLabel("Picco massimo: —")
        self.lbl_massimi.setObjectName("etichetta")
        riga.addWidget(self.lbl_massimi)
        riga.addStretch(1)
        consiglio = QLabel("Ideale: picchi tra −6 e −3 dB, mai CLIP")
        consiglio.setObjectName("etichetta")
        riga.addWidget(consiglio)
        b = QPushButton("Azzera")
        b.setObjectName("piccolo")
        b.setToolTip("Azzera il picco massimo, le spie CLIP e la media del bilanciamento")
        b.clicked.connect(self._clip_azzerati_da_pulsante)
        riga.addWidget(b)
        lay.addLayout(riga)
        self.lbl_bilanciamento = QLabel("Bilanciamento L/R: —")
        self.lbl_bilanciamento.setObjectName("etichetta")
        self.lbl_bilanciamento.setToolTip(
            "Differenza di livello medio tra destro e sinistro sulla musica (le pause non "
            "contano), da quando hai aperto l'ingresso o premuto Azzera.\nSi corregge dalla "
            "scheda audio prima di registrare, oppure dopo con «Bilancia i canali» in Esporta.")
        lay.addWidget(self.lbl_bilanciamento)
        return riquadro

    def _crea_bozze(self):
        riquadro, lay = _scheda("Bozze")
        self.tabella = QTableWidget(0, 5)
        self.tabella.setHorizontalHeaderLabels(["Data", "Nome", "Durata", "Formato", "Stato"])
        self.tabella.verticalHeader().setVisible(False)
        self.tabella.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabella.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabella.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabella.setAlternatingRowColors(True)
        self.tabella.setShowGrid(False)
        h = self.tabella.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        self.tabella.doubleClicked.connect(lambda *_: self._apri_cartella_bozza())
        self.tabella.itemSelectionChanged.connect(self._selezione_bozze)
        lay.addWidget(self.tabella, 1)

        riga = QHBoxLayout()
        self.lbl_cartella = QLabel("")
        self.lbl_cartella.setObjectName("etichetta")
        self.lbl_cartella.setTextInteractionFlags(Qt.TextSelectableByMouse)
        riga.addWidget(self.lbl_cartella, 1)
        b_cartella = QPushButton("Cambia cartella…")
        b_cartella.setObjectName("piccolo")
        b_cartella.clicked.connect(self._cambia_cartella)
        riga.addWidget(b_cartella)
        self.btn_apri = QPushButton("Apri cartella")
        self.btn_apri.setObjectName("piccolo")
        self.btn_apri.clicked.connect(self._apri_cartella_bozza)
        riga.addWidget(self.btn_apri)
        self.btn_esporta = QPushButton("Esporta…")
        self.btn_esporta.setObjectName("piccolo")
        self.btn_esporta.setToolTip("Crea il master e la copia CD 16 bit / 44,1 kHz")
        self.btn_esporta.clicked.connect(self._esporta_bozza)
        riga.addWidget(self.btn_esporta)
        self.btn_ao = QPushButton("Apri in AudioOptimizer")
        self.btn_ao.setObjectName("piccolo")
        self.btn_ao.setToolTip("Apre la registrazione in AudioOptimizer per il restauro (clic, "
                               "crepitio, rombo), la divisione in brani e il suono")
        self.btn_ao.clicked.connect(self._apri_in_audiooptimizer)
        riga.addWidget(self.btn_ao)
        self.btn_cestino = QPushButton("Sposta nel cestino")
        self.btn_cestino.setObjectName("piccolo")
        self.btn_cestino.clicked.connect(self._cestina_bozza)
        riga.addWidget(self.btn_cestino)
        lay.addLayout(riga)
        self._selezione_bozze()
        return riquadro

    # ------------------------------------------------------------ elenchi
    # ------------------------------------------------------------ sorgente
    def riempi_sorgenti(self, voluta=None):
        """Scheda audio, suono del computer e (Windows 11) le app con l'audio aperto."""
        voluta = voluta if voluta is not None else (self.cb_sorgente.currentData() or "scheda")
        self.cb_sorgente.blockSignals(True)
        self.cb_sorgente.clear()
        self._app = {}
        self.cb_sorgente.addItem("Scheda audio (ingressi)", "scheda")
        ses = cattura.sessioni() if cattura.disponibile() else {}
        if cattura.MAC:
            self._sorgenti_mac(ses)
        elif cattura.disponibile():
            self.cb_sorgente.addItem("Suono del computer (tutto)", "sistema")
            self._aggiungi_app(ses)
        k = self.cb_sorgente.findData(voluta)
        self.cb_sorgente.setCurrentIndex(max(0, k))
        self.cb_sorgente.blockSignals(False)

    def _voce_grigia(self, testo):
        self.cb_sorgente.addItem(testo, "")
        voce = self.cb_sorgente.model().item(self.cb_sorgente.count() - 1)
        voce.setEnabled(False)
        voce.setToolTip(testo)

    def _aggiungi_app(self, ses):
        if ses.get("ok") and not ses.get("per_app"):
            self._voce_grigia("Singole app: servono Windows 11")
        elif ses.get("ok"):
            for a in ses["app"]:
                chiave = "app:%s" % str(a.get("exe", "")).lower()
                if chiave in self._app:
                    continue
                self._app[chiave] = a
                testo = "App: %s" % (a.get("nome") or a.get("exe"))
                if not a.get("attiva"):
                    testo += " (ferma)"
                self.cb_sorgente.addItem(testo, chiave)
            if not ses["app"]:
                self._voce_grigia("Nessuna app sta suonando: avviala e premi ↻")

    @staticmethod
    def _motivo_mac(ses):
        """Perché «Suono del Mac» non si può usare (None se si può), detto in modo che
        si sappia cosa fare."""
        if not cattura.disponibile():
            if cattura.problema() == "bloccato" and cattura.traslocata():
                return ("macOS blocca la cattura perché VinylRecord è avviato dal .dmg o dalla "
                        "cartella Download: sposta la cartella VinylRecord in Applicazioni e riaprila")
            if cattura.problema() == "bloccato":
                return ("macOS blocca il programma di cattura: nel Terminale scrivi «xattr -dr "
                        "com.apple.quarantine » (con lo spazio), trascina la cartella VinylRecord, "
                        "premi Invio e riapri VinylRecord")
            return "manca il programma di cattura: scarica di nuovo il .dmg e sostituisci la cartella"
        if not cattura.permesso_nel_pacchetto():
            return "scarica una volta il .dmg della versione nuova (il permesso sta dentro l'app)"
        if ses.get("supportato") is False:
            return ("serve macOS 14.2 o più recente; in alternativa installa AudioLab Cavo "
                    "(Informazioni → Impostazioni)")
        if not ses.get("ok"):
            return "il programma di cattura non risponde (%s): premi ↻ per riprovare" % (
                ses.get("errore") or "nessuna risposta")
        return None

    def _sorgenti_mac(self, ses):
        motivo = self._motivo_mac(ses)
        if motivo:
            self._voce_grigia("Suono del Mac: " + motivo)
        else:
            self.cb_sorgente.addItem("Suono del Mac (tutto)", "sistema")
            self._aggiungi_app(ses)
        if cattura.disponibile() and ses.get("cavo"):
            self.cb_sorgente.addItem("Suono del Mac con AudioLab Cavo", "cavo")
        elif cattura.disponibile():
            self._voce_grigia("Suono del Mac con AudioLab Cavo: installalo da Informazioni → "
                              "Impostazioni")

    def _avviso_microfono(self):
        """Mac: senza il permesso del microfono macOS dà a VinylRecord solo silenzio dagli
        ingressi (scheda audio e AudioLab Cavo). Lo si dice subito."""
        if not (cattura.MAC and cattura.disponibile()):
            return
        if cattura.microfono() in ("negato", "limitato"):
            self._mostra_ingresso(
                self.lbl_ingresso.text() + "\nAttenzione: macOS non permette a VinylRecord di usare "
                "gli ingressi audio, quindi si registra solo silenzio. Impostazioni di Sistema → "
                "Privacy e sicurezza → Microfono → attiva VinylRecord, poi riapri il programma.",
                False)

    def aggiorna_sorgenti(self):
        if self.reg.registra:
            return
        prima = self.cb_sorgente.currentData()
        self.riempi_sorgenti(prima)
        if self.cb_sorgente.currentData() != prima or self.sorgente() != "scheda":
            self._cambio_sorgente()

    def sorgente(self):
        """scheda, sistema, app o cavo (Mac, con AudioLab Cavo)."""
        d = self.cb_sorgente.currentData() or "scheda"
        return "app" if d.startswith("app:") else d

    def _cambio_sorgente(self):
        if self.reg.registra:
            return
        self.imp.set("sorgente", self.cb_sorgente.currentData() or "scheda")
        self._abilita_scelte_scheda()
        self.riempi_driver()

    def _abilita_scelte_scheda(self):
        scheda = self.sorgente() == "scheda"
        for w in (self.cb_driver, self.cb_scheda, self.cb_ingressi, self.cb_frequenza):
            w.setEnabled(scheda and not self.reg.registra)
        if not scheda and not self.reg.registra:
            # il Driver resta sceglibile: un driver della scheda riporta a «Scheda audio»
            self.cb_driver.setEnabled(self.cb_driver.count() > 1)
        if not scheda:
            self.chk_esclusivo.setVisible(False)
        if (not scheda and not cattura.MAC and self.sorgente() in ("sistema", "app")
                and not self.reg.registra):
            self.cb_scheda.setEnabled(self.cb_scheda.count() > 1)
        if not scheda and cattura.MAC and not self.reg.registra:
            # Mac, suono del Mac o app: Scheda e Frequenza sono quelle dell'uscita del Mac
            self.cb_scheda.setEnabled(self.cb_scheda.count() > 1)
            self.cb_frequenza.setEnabled(self.cb_frequenza.count() > 1)

    def _cambia_uscita_mac(self):
        """Mac: scelta un'altra uscita nel menu Scheda. Si cambia l'uscita del Mac e si
        riapre la cattura (col Cavo l'uscita multipla va rifatta)."""
        d = self.cb_scheda.currentData() or {}
        uid = d.get("uid")
        if not uid:
            return
        self.reg.chiudi()               # col Cavo rimette l'uscita di prima e toglie quella multipla
        cattura.imposta_uscita(uid)
        self.apri_sistema()

    def _sposta_app(self):
        """Windows: manda l'app scelta sull'uscita del menu Scheda. La cattura dell'app non
        si ferma: prende l'audio dell'app ovunque suoni."""
        app = self._app.get(self.cb_sorgente.currentData())
        d = self.cb_scheda.currentData() or {}
        if not app or not d.get("app"):
            return
        ok, errore = cattura.instrada(app["pid"], d.get("uid") or "")
        nome = app.get("nome") or app.get("exe")
        if ok:
            self.lbl_info.setText("%s ora suona su: %s" % (nome, self.cb_scheda.currentText()))
        else:
            self.lbl_info.setText("Windows non ha spostato %s (%s): puoi farlo da Impostazioni → "
                                  "Audio → Mixer volume. La registrazione va comunque." % (nome, errore))

    def _cambia_frequenza_mac(self):
        """Mac: scelta un'altra frequenza: si cambia quella dell'uscita e si riapre la cattura."""
        uid = (self.cb_scheda.currentData() or {}).get("uid")
        hz = self.cb_frequenza.currentData()
        if not uid or not hz:
            return
        self.reg.chiudi()
        ottenuta = cattura.imposta_frequenza(uid, hz)
        self.apri_sistema()
        vera = (self.reg.config or {}).get("frequenza")
        if ottenuta != hz:
            self._mostra_ingresso(self.lbl_ingresso.text() + "\nL'uscita non ha accettato %s." %
                                  _khz(hz), False)
        elif vera and vera != hz:
            self._mostra_ingresso(self.lbl_ingresso.text() + "\nL'uscita è a %s, ma macOS consegna "
                                  "la cattura a %s: si registra a %s." % (_khz(hz), _khz(vera),
                                                                           _khz(vera)), False)

    def apri_sistema(self):
        """Sorgenti «Suono del computer» e «App»: apre la cattura dell'uscita predefinita
        (tutta, o solo l'app scelta)."""
        app = self._app.get(self.cb_sorgente.currentData()) if self.sorgente() == "app" else None
        self.reg.chiudi()
        self._abilita_scelte_scheda()
        self._caricamento = True
        for cb in (self.cb_driver, self.cb_scheda, self.cb_ingressi, self.cb_frequenza):
            cb.clear()
        self.cb_driver.addItem("Suono del computer", (None, "Suono del computer"))
        # anche i driver della scheda: sceglierne uno passa alla sorgente «Scheda audio»
        try:
            drv = dispositivi.elenco_driver() if dispositivi.errore_libreria() is None else []
        except Exception:
            drv = []
        if drv:
            self.cb_driver.insertSeparator(self.cb_driver.count())
            for indice, nome, mostrato in drv:
                self.cb_driver.addItem("%s (scheda audio)" % mostrato, (indice, nome))
        self._caricamento = False
        # Windows, suono del computer: l'uscita da registrare si sceglie (Cavo 1, Cavo 2…)
        win_sistema = not cattura.MAC and self.sorgente() == "sistema"
        win_app = not cattura.MAC and self.sorgente() == "app" and app is not None
        lista = cattura.uscite() if (cattura.MAC or win_sistema or win_app) else {}
        uscita_win = None
        if win_sistema and lista.get("uscite"):
            voluta = self.imp.get("uscita_windows")
            if voluta in [u["uid"] for u in lista["uscite"]]:
                uscita_win = voluta
        inf = cattura.info(uscita=uscita_win) if uscita_win else cattura.info()
        self._info_sistema = inf
        if not inf.get("ok"):
            self.btn_rec.setEnabled(False)
            self.vu.spento()
            self._mostra_ingresso("Non riesco a catturare il suono del computer: %s" %
                                  inf.get("errore", "errore sconosciuto"), False)
            return
        rate = int(inf.get("rate") or 48000)
        dispositivo = inf.get("dispositivo") or "uscita predefinita"
        self._caricamento = True
        voci = lista.get("uscite")
        if win_app and voci:
            # Windows, singola app: la Scheda sceglie su quale uscita suona l'app
            dove = cattura.instradamento(app["pid"])
            self.cb_scheda.addItem("Uscita predefinita di Windows",
                                   {"indice": None, "nome": dispositivo, "uid": "", "app": True,
                                    "ingressi": 2, "frequenza": rate})
            for u in voci:
                self.cb_scheda.addItem(u["nome"], {"indice": None, "nome": u["nome"], "uid": u["uid"],
                                                   "app": True, "ingressi": 2, "frequenza": rate})
            k = next((i + 1 for i, u in enumerate(voci) if dove and u["uid"] == dove), 0)
            self.cb_scheda.setCurrentIndex(k)
            self.cb_scheda.setToolTip("Uscita su cui suona l'app (come in Impostazioni → Audio → "
                                      "Mixer volume). La registrazione dell'app non cambia.")
            self._instradabile = dove is not None
            voci = None
        if voci:
            att = uscita_win or lista.get("attuale")
            for u in voci:
                self.cb_scheda.addItem(u["nome"], {"indice": None, "nome": u["nome"], "uid": u["uid"],
                                                   "ingressi": 2, "frequenza": rate})
            k = next((i for i, u in enumerate(voci) if u["uid"] == att), -1)
            if k < 0:
                k = next((i for i, u in enumerate(voci) if u["nome"] == dispositivo), 0)
            self.cb_scheda.setCurrentIndex(k)
            self.cb_scheda.setToolTip(
                "Uscita del Mac: dove senti il suono. La registrazione non cambia, resta digitale."
                if cattura.MAC else
                "Uscita da registrare (anche i cavi virtuali come Cavo 1 e Cavo 2). L'uscita "
                "predefinita di Windows non cambia.")
        elif not cattura.MAC and self.sorgente() == "app" and self.cb_scheda.count() == 0:
            # Windows, singola app: si registra l'app ovunque suoni
            self.cb_scheda.addItem("Qualsiasi uscita (l'audio dell'app ovunque suoni)",
                                   {"indice": None, "nome": dispositivo, "ingressi": 2,
                                    "frequenza": rate})
        elif self.cb_scheda.count() == 0:
            self.cb_scheda.addItem(dispositivo, {"indice": None, "nome": dispositivo,
                                                 "ingressi": 2, "frequenza": rate})
        self.cb_ingressi.addItem("1-2", [0, 1])
        uid = (self.cb_scheda.currentData() or {}).get("uid") if cattura.MAC else None
        possibili = [int(x) for x in cattura.frequenze(uid).get("frequenze", [])] if uid else []
        if rate not in possibili:
            possibili = sorted(set(possibili + [rate]))
        for hz in possibili:
            self.cb_frequenza.addItem(_khz(hz), hz)
        self.cb_frequenza.setCurrentIndex(max(0, self.cb_frequenza.findData(rate)))
        if cattura.MAC:
            self.cb_frequenza.setToolTip("Frequenza dell'uscita del Mac: cambiandola qui si cambia "
                                         "anche l'uscita. Più alta della sorgente non aggiunge "
                                         "qualità (Spotify e YouTube sono a 44,1 o 48 kHz).")
        else:
            self.cb_frequenza.setToolTip("La frequenza la decide Windows: Impostazioni → Sistema → "
                                         "Audio → dispositivo di uscita → Proprietà → Formato.")
        self._caricamento = False
        self._abilita_scelte_scheda()
        cavo = self.sorgente() == "cavo"
        if app is not None:
            nome_app = app.get("nome") or app.get("exe")
            fabbrica, cosa = cattura.fabbrica_app(app["pid"]), "l'audio di %s" % nome_app
        elif cavo:
            fabbrica, cosa = cattura.fabbrica_cavo(), "il suono del Mac con AudioLab Cavo"
        else:
            fabbrica = cattura.fabbrica_sistema(uscita_win)
            cosa = "il suono del computer"
        try:
            self.reg.apri(None, "Suono del computer", [0, 1], rate, fabbrica=fabbrica)
        except Exception as e:
            self.btn_rec.setEnabled(False)
            self.vu.spento()
            self._mostra_ingresso("Non riesco a catturare %s: %s" % (cosa, e), False)
            return
        self.vu.imposta_canali(2)
        self.btn_rec.setEnabled(True)
        vera = (self.reg.config or {}).get("frequenza") or rate
        if vera != rate:
            # la cattura arriva a un'altra frequenza: si registra (e si mostra) quella vera
            self._caricamento = True
            if self.cb_frequenza.findData(vera) < 0:
                self.cb_frequenza.addItem(_khz(vera), vera)
            self.cb_frequenza.setCurrentIndex(self.cb_frequenza.findData(vera))
            self._caricamento = False
            rate = vera
        if app is not None:
            self._mostra_ingresso("Ingresso aperto: app %s · %s\nSi registra solo l'audio di questa "
                                  "app; il livello dipende dal suo volume." % (nome_app, _khz(rate)),
                                  True)
        else:
            self._mostra_ingresso("Ingresso aperto: suono del %s · %s · %s\nIl livello "
                                  "dipende dal volume delle app%s." % (
                                      "Mac" if cattura.MAC else "computer", dispositivo, _khz(rate),
                                      "" if cattura.MAC else " e di Windows"), True)
        if cavo:
            self._mostra_ingresso("Ingresso aperto: suono del Mac con AudioLab Cavo · %s\nFinché "
                                  "l'ingresso resta aperto l'uscita del Mac è «%s + AudioLab Cavo» "
                                  "(il volume si regola dalle casse o dalla scheda); cambiando "
                                  "sorgente o chiudendo VinylRecord torna com'era." % (
                                      _khz(rate), dispositivo), True)
            self._avviso_microfono()
        elif cattura.MAC:
            self.lbl_ingresso.setText(self.lbl_ingresso.text() + "\nSe i livelli restano fermi "
                                      "con l'audio che suona: Impostazioni di Sistema → Privacy e "
                                      "sicurezza → Registrazione schermo e audio di sistema → "
                                      "consenti VinylRecord, poi premi ↻.")
            self._adatta_messaggio()

    def riempi_driver(self):
        if self.reg.registra:
            return
        if self.sorgente() in ("sistema", "app", "cavo"):
            self.apri_sistema()
            return
        self.reg.chiudi()
        self._caricamento = True
        self.cb_driver.clear()
        errore = dispositivi.errore_libreria()
        drv = dispositivi.elenco_driver()
        for indice, nome, mostrato in drv:
            self.cb_driver.addItem(mostrato, (indice, nome))
        scelto = self._indice_salvato(self.cb_driver, self.imp.get("driver"), lambda d: d[1])
        self.cb_driver.setCurrentIndex(scelto)
        self._caricamento = False
        if errore is not None:
            self._mostra_ingresso("La libreria audio non si carica: %s" % errore, False)
            self._svuota_da("scheda")
            return
        if not drv:
            self._mostra_ingresso("Nessuna scheda audio con ingressi trovata. Collega la "
                                  "scheda e premi Riprova.", False)
            self._svuota_da("scheda")
            return
        self.riempi_schede()

    def riempi_schede(self):
        self.reg.chiudi()
        self._caricamento = True
        self.cb_scheda.clear()
        d = self.cb_driver.currentData()
        schede = dispositivi.elenco_schede(d[0]) if d else []
        for s in schede:
            self.cb_scheda.addItem(s["nome"], s)
        self.cb_scheda.setCurrentIndex(
            self._indice_salvato(self.cb_scheda, self.imp.get("scheda"), lambda s: s["nome"]))
        self.chk_esclusivo.setVisible(bool(d) and d[1] == "Windows WASAPI")
        self._caricamento = False
        if not schede:
            self._mostra_ingresso("Questo driver non ha schede con ingressi.", False)
            self._svuota_da("ingressi")
            return
        self.riempi_ingressi()

    def riempi_ingressi(self):
        self.reg.chiudi()
        self._caricamento = True
        self.cb_ingressi.clear()
        s = self.cb_scheda.currentData()
        for testo, canali in dispositivi.coppie_ingressi(s["ingressi"] if s else 0):
            self.cb_ingressi.addItem(testo, canali)
        self.cb_ingressi.setCurrentIndex(
            self._indice_salvato(self.cb_ingressi, self.imp.get("ingressi"), None))
        self._caricamento = False
        self.riempi_frequenze()

    def riempi_frequenze(self):
        self.reg.chiudi()
        self._caricamento = True
        self.cb_frequenza.clear()
        self.cb_frequenza.setToolTip("")
        d, s, canali = self._scelte()
        possibili = []
        if d and s and canali:
            possibili = dispositivi.frequenze_possibili(s["indice"], d[1], canali,
                                                        self.chk_esclusivo.isChecked())
        # se il controllo non dice niente si mostrano tutte: l'apertura spiegherà l'errore
        for f in possibili or dispositivi.FREQUENZE:
            self.cb_frequenza.addItem(_khz(f), f)
        voluta = self.imp.get("frequenza")
        k = self.cb_frequenza.findData(voluta)
        if k < 0:
            k = self.cb_frequenza.findData(96000)
        if k < 0:
            k = self.cb_frequenza.count() - 1
        self.cb_frequenza.setCurrentIndex(max(0, k))
        self._caricamento = False
        self.apri_ingresso()

    def _indice_salvato(self, cb, valore, estrai):
        for i in range(cb.count()):
            dato = cb.itemData(i)
            testo = estrai(dato) if estrai else cb.itemText(i)
            if valore and testo == valore:
                return i
        return 0 if cb.count() else -1

    def _svuota_da(self, livello):
        ordine = ["scheda", "ingressi", "frequenza"]
        cb = {"scheda": self.cb_scheda, "ingressi": self.cb_ingressi,
              "frequenza": self.cb_frequenza}
        self._caricamento = True
        for n in ordine[ordine.index(livello):]:
            cb[n].clear()
        self._caricamento = False
        self.btn_rec.setEnabled(False)
        self.vu.spento()

    def _scelte(self):
        return (self.cb_driver.currentData(), self.cb_scheda.currentData(),
                self.cb_ingressi.currentData())

    def _cambio(self, cosa):
        if (cosa == "driver" and self.sorgente() != "scheda" and not self._caricamento
                and not self.reg.registra):
            d = self.cb_driver.currentData()
            if d and d[0] is not None:
                # scelto un driver della scheda: si passa alla sorgente «Scheda audio»
                self.imp.set("driver", d[1])
                self.cb_sorgente.setCurrentIndex(self.cb_sorgente.findData("scheda"))
            return
        if (cosa == "scheda" and not cattura.MAC and self.sorgente() == "app"
                and not self._caricamento):
            self._sposta_app()
            return
        if (cosa == "scheda" and not cattura.MAC and self.sorgente() == "sistema"
                and not self._caricamento and not self.reg.registra):
            uid = (self.cb_scheda.currentData() or {}).get("uid")
            if uid:
                self.imp.set("uscita_windows", uid)
                self.apri_sistema()
            return
        if (cosa in ("scheda", "frequenza") and cattura.MAC and self.sorgente() != "scheda"
                and not self._caricamento and not self.reg.registra):
            if cosa == "scheda":
                self._cambia_uscita_mac()
            else:
                self._cambia_frequenza_mac()
            return
        if self._caricamento or self.reg.registra or self.sorgente() != "scheda":
            return
        if cosa == "driver":
            self.riempi_schede()
        elif cosa == "scheda":
            self.riempi_ingressi()
        elif cosa == "ingressi":
            self.riempi_frequenze()
        else:
            self.apri_ingresso()

    def _esclusivo_cambiato(self, valore):
        self.imp.set("esclusivo", bool(valore))
        if not self._caricamento and not self.reg.registra and self.sorgente() == "scheda":
            self.riempi_frequenze()

    def _formato_cambiato(self, *_):
        for chiave, b in self.btn_formato.items():
            if b.isChecked():
                self.imp.set("formato", chiave)

    def formato(self):
        for chiave, b in self.btn_formato.items():
            if b.isChecked():
                return chiave
        return "pcm24"

    # ------------------------------------------------------------ ingresso
    def apri_ingresso(self):
        if self.reg.registra:
            return
        d, s, canali = self._scelte()
        f = self.cb_frequenza.currentData()
        if not (d and s and canali and f):
            self.btn_rec.setEnabled(False)
            return
        try:
            self.reg.apri(s["indice"], d[1], canali, f, self.chk_esclusivo.isChecked())
        except Exception as e:
            self.btn_rec.setEnabled(False)
            self.vu.spento()
            self._mostra_ingresso(dispositivi.messaggio_errore(e, d[1], f), False)
            return
        self.imp.set("driver", d[1])
        self.imp.set("scheda", s["nome"])
        self.imp.set("ingressi", self.cb_ingressi.currentText())
        self.imp.set("frequenza", int(f))
        self.vu.imposta_canali(len(canali))
        self.btn_rec.setEnabled(True)
        self._mostra_ingresso("Ingresso aperto: %s · ingressi %s · %s" % (
            self.cb_driver.currentText().replace(" (consigliato)", ""),
            self.cb_ingressi.currentText(), _khz(f)), True)
        self._avviso_microfono()

    def _mostra_ingresso(self, testo, ok):
        self.lbl_ingresso.setObjectName("ok" if ok else "errore")
        self.lbl_ingresso.setText(testo)
        self.lbl_ingresso.style().unpolish(self.lbl_ingresso)
        self.lbl_ingresso.style().polish(self.lbl_ingresso)
        self._adatta_messaggio()

    def _adatta_messaggio(self):
        """Il messaggio sotto l'Ingresso va a capo: Qt non conta quell'altezza nella misura
        minima del contenuto, quindi la si imposta a mano (se la finestra è bassa il
        contenuto scorre, così niente si sovrappone)."""
        lbl = self.lbl_ingresso
        larghezza = lbl.width() if lbl.width() > 50 else 480
        h = lbl.heightForWidth(larghezza) if lbl.text() else 0
        if lbl.minimumHeight() != max(0, h):
            lbl.setMinimumHeight(max(0, h))


    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if hasattr(self, "lbl_ingresso"):
            self._adatta_messaggio()

    def _blocca_scelte(self, bloccate):
        for w in (self.cb_sorgente, self.btn_app, self.cb_driver, self.cb_scheda, self.cb_ingressi,
                  self.cb_frequenza, self.chk_esclusivo, self.btn_riprova, self.ed_nome,
                  *self.btn_formato.values()):
            w.setEnabled(not bloccate)
        if not bloccate:
            self._abilita_scelte_scheda()

    # ------------------------------------------------------------ livelli
    def _aggiorna_livelli(self):
        if not self.reg.aperto:
            return
        p, c = self.reg.leggi_livelli()
        if p is None:
            return
        self.vu.aggiorna(registratore.a_db(p), c > 0)
        self.vu.aggiungi_energia(*self.reg.leggi_energia())

    def _clip_azzerati(self):
        self.reg.azzera_clip()
        self.lbl_massimi.setText("Picco massimo: —")
        self._mostra_bilanciamento()

    def _mostra_bilanciamento(self):
        """«Bilanciamento L/R: destro più forte di 0,9 dB · su 1:23 di musica»."""
        self.lbl_bilanciamento.setVisible(self.vu.n == 2)
        diff = self.vu.differenza_db()
        rate = (self.reg.config or {}).get("frequenza")
        secondi = self.vu.frame_musica / float(rate) if rate else None
        if diff is None or (secondi is not None and secondi < 2.0):
            self.lbl_bilanciamento.setText("Bilanciamento L/R: —")
            return
        if abs(diff) < 0.2:
            testo = "uguali (%s dB)" % ("%.1f" % abs(diff)).replace(".", ",")
        else:
            testo = "%s più forte di %s dB" % ("destro" if diff > 0 else "sinistro",
                                              ("%.1f" % abs(diff)).replace(".", ","))
        if secondi is not None:
            testo += " · su %d:%02d di musica" % (int(secondi) // 60, int(secondi) % 60)
        self.lbl_bilanciamento.setText("Bilanciamento L/R: " + testo)

    def _clip_azzerati_da_pulsante(self):
        self.vu.azzera_massimi()
        self._clip_azzerati()

    # ------------------------------------------------------------ registrazione
    def _premuto_rec(self):
        if self.reg.registra:
            self.ferma_registrazione()
        else:
            self.avvia_registrazione()

    def avvia_registrazione(self):
        if not self.reg.aperto:
            self.btn_rec.setChecked(False)
            return
        radice = self.imp.cartella()
        try:
            os.makedirs(radice, exist_ok=True)
            libero = shutil.disk_usage(radice).free
        except OSError as e:
            self.btn_rec.setChecked(False)
            QMessageBox.warning(self, NOME_APP, "Non riesco a usare la cartella:\n%s\n\n%s" %
                                (radice, e))
            return
        if libero < SPAZIO_MINIMO:
            r = QMessageBox.question(
                self, NOME_APP, "Sul disco restano solo %s liberi. Registrare lo stesso?" %
                _gb(libero), QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                self.btn_rec.setChecked(False)
                return
        d, s, _ = self._scelte()
        cfg = self.reg.config
        formato = self.formato()
        try:
            b = bozze.nuova(radice, self.ed_nome.text(), cfg["frequenza"], formato,
                            cfg["n_canali"], s["nome"] if s else "", d[1] if d else "")
            if self.sorgente() == "sistema":
                b.aggiorna(sorgente="suono del computer")
            elif self.sorgente() == "app":
                a = self._app.get(self.cb_sorgente.currentData(), {})
                b.aggiorna(sorgente="app: %s" % (a.get("nome") or a.get("exe") or "?"))
            self.reg.avvia(b.wav, formato)
        except OSError as e:
            self.btn_rec.setChecked(False)
            QMessageBox.warning(self, NOME_APP, "Non riesco a creare il file:\n%s" % e)
            return
        self.bozza = b
        self.btn_rec.setChecked(True)
        self.btn_rec.setText("■  Ferma")
        self._mostra_pausa_scarta(True)
        self._blocca_scelte(True)
        self.aggiorna_bozze()

    def _mostra_pausa_scarta(self, attivi):
        for b in (self.btn_pausa, self.btn_scarta):
            b.setEnabled(attivi)
        self.btn_pausa.setChecked(False)
        self.btn_pausa.setText("❚❚  Pausa")

    def _premuto_pausa(self):
        if not self.reg.registra or self.bozza is None:
            self._mostra_pausa_scarta(False)
            return
        if self.reg.in_pausa:
            self.reg.riprendi()
            self.btn_pausa.setChecked(False)
            self.btn_pausa.setText("❚❚  Pausa")
        else:
            punto = self.reg.pausa()
            self.btn_pausa.setChecked(True)
            self.btn_pausa.setText("▶  Riprendi")
            if punto is not None:
                pause = list(self.bozza.dati.get("pause", []))
                pause.append(round(punto, 3))
                try:
                    self.bozza.aggiorna(pause=pause)
                except OSError:
                    pass

    def scarta_registrazione(self):
        if not self.reg.registra or self.bozza is None:
            return
        secondi, _, _ = self.reg.stato_registrazione()
        r = QMessageBox.question(
            self, NOME_APP, "Scartare questa registrazione (%s)?\n\nVerrà spostata nel "
            "cestino: potrai ancora recuperarla da lì." % bozze.durata_testo(secondi),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r != QMessageBox.Yes or not self.reg.registra:
            return
        from PySide6.QtCore import QFile
        b = self.bozza
        self.ferma_registrazione()
        if QFile.moveToTrash(b.cartella):
            self.lbl_info.setText("Registrazione scartata (nel cestino).")
        else:
            r = QMessageBox.question(
                self, NOME_APP, "Non riesco a spostarla nel cestino.\n\nCancellarla "
                "definitivamente? Non si potrà più recuperare.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r == QMessageBox.Yes:
                try:
                    shutil.rmtree(b.cartella)
                    self.lbl_info.setText("Registrazione cancellata.")
                except OSError as e:
                    QMessageBox.warning(self, NOME_APP, "Non riesco a cancellarla: %s" % e)
            else:
                self.lbl_info.setText("Registrazione tenuta tra le bozze.")
        self.lbl_cronometro.setText("0:00:00")
        self.aggiorna_bozze()

    def ferma_registrazione(self, messaggio=None):
        secondi = self.reg.ferma() if self.reg.registra else None
        b, self.bozza = self.bozza, None
        if b is not None:
            if secondi is None:
                try:
                    secondi = wavlive.leggi_info(b.wav)["frame"] / float(b.dati["frequenza"])
                except (OSError, ValueError):
                    secondi = 0.0
            b.aggiorna(stato="completa", durata=round(secondi, 2))
        self.btn_rec.setChecked(False)
        self.btn_rec.setText("●  Registra")
        self._mostra_pausa_scarta(False)
        self._blocca_scelte(False)
        self.btn_rec.setEnabled(self.reg.aperto)
        self.aggiorna_bozze()
        if b is not None:
            testo = "Salvata: %s (%s)" % (os.path.basename(b.cartella), bozze.durata_testo(secondi))
            self.lbl_info.setText(testo + ("\n" + messaggio if messaggio else ""))
            if secondi and secondi > 0.5:
                self._salva_auto(b, testo)

    # ------------------------------------------------------------ salvataggio automatico
    def _salva_auto(self, b, testo):
        """Dopo lo Stop: esporta da solo nel formato scelto in Impostazioni (in sottofondo)
        e, se chiesto, sposta la bozza nel cestino quando il file è pronto."""
        import esporta
        scelta = self.imp.get("salva_auto")
        lav = esporta.lavori_auto(bozze.apri(b.cartella), self.imp.cartella_esporta(), scelta)
        if not lav:
            return
        if getattr(self, "_auto", None) is not None:
            self._auto["coda"].append((b, testo, lav))
            return
        self._avvia_auto(b, testo, lav)

    def _avvia_auto(self, b, testo, lav):
        import esporta
        stato = {"bozza": b, "testo": testo, "lav": lav, "frazione": 0.0, "esito": None,
                 "coda": getattr(self, "_auto", None) and self._auto["coda"] or [],
                 "nome": esporta.SALVA_AUTO[self.imp.get("salva_auto")]}

        def lavora():
            try:
                os.makedirs(self.imp.cartella_esporta(), exist_ok=True)
                for x in lav:
                    esporta.esporta(b.wav, x["percorso"], x["formato"], x["sr"], dither=x["dither"],
                                    avanzamento=lambda f: stato.__setitem__("frazione", f),
                                    contenitore=x["contenitore"], titolo=x["titolo"])
                stato["esito"] = ("ok", [x["percorso"] for x in lav])
            except Exception as e:
                stato["esito"] = ("errore", e)

        self._auto = stato
        stato["thread"] = threading.Thread(target=lavora, name="salva_auto", daemon=True)
        stato["thread"].start()
        if getattr(self, "timer_auto", None) is None:
            self.timer_auto = QTimer(self)
            self.timer_auto.timeout.connect(self._controlla_auto)
        self.timer_auto.start(200)

    def _controlla_auto(self):
        st = self._auto
        if st is None:
            return
        registra = self.reg.registra
        if st["esito"] is None:
            if not registra:
                self.lbl_info.setText("%s\nSalvo in %s… %d%%" % (st["testo"], st["nome"],
                                                                 int(st["frazione"] * 100)))
            return
        self.timer_auto.stop()
        esito, dato = st["esito"]
        if esito == "ok":
            fine = "%s\nSalvata anche in %s: %s" % (st["testo"], st["nome"],
                                                    ", ".join(os.path.basename(p) for p in dato))
            if self.imp.get("salva_auto_solo"):
                from PySide6.QtCore import QFile
                if QFile.moveToTrash(st["bozza"].cartella):
                    fine += "\nLa bozza è nel cestino."
                else:
                    fine += "\nNon sono riuscito a spostare la bozza nel cestino: l'ho lasciata."
                self.aggiorna_bozze()
        else:
            fine = "%s\nSalvataggio in %s non riuscito: %s (la bozza c'è, puoi usare Esporta…)" % (
                st["testo"], st["nome"], dato)
        if not registra:
            self.lbl_info.setText(fine)
        coda = st["coda"]
        self._auto = None
        if coda:
            b, testo, lav = coda.pop(0)
            self._avvia_auto(b, testo, lav)
            self._auto["coda"] = coda

    def aspetta_salvataggio(self, secondi=120):
        """Chiusura del programma (e prove): attende che il salvataggio automatico finisca,
        così non restano file a metà."""
        import time
        fine = time.time() + secondi
        while getattr(self, "_auto", None) is not None and time.time() < fine:
            QApplication.processEvents()
            time.sleep(0.05)
            if self._auto is not None and self._auto["esito"] is not None:
                self._controlla_auto()

    def _aggiorna_stato(self):
        msg = self.reg.controlla()
        if self.bozza is not None:
            secondi, byte, attesa = self.reg.stato_registrazione()
            if not self.reg.registra:
                # fermata da sola (scheda scollegata, disco pieno, limite 4 GB)
                self.ferma_registrazione(msg or self.reg.motivo_stop)
                QMessageBox.warning(self, NOME_APP, msg or self.reg.motivo_stop or
                                    "Registrazione fermata.")
                msg = None
            else:
                self.lbl_cronometro.setText(bozze.durata_testo(secondi) +
                                            ("  ❚❚" if self.reg.in_pausa else ""))
                try:
                    libero = _gb(shutil.disk_usage(self.bozza.cartella).free)
                except OSError:
                    libero = "?"
                info = "%s · %s · spazio libero %s" % (
                    wavlive.FORMATI[self.bozza.dati["formato"]][2], _gb(byte), libero)
                if self.reg.dropout:
                    info += " · interruzioni: %d" % self.reg.dropout
                if self.reg.in_pausa:
                    info = "In pausa · " + info
                self.lbl_info.setText(info)
        if msg:
            self.btn_rec.setEnabled(False)
            self.vu.spento()
            self._mostra_ingresso(msg + " Ricollega la scheda e premi Riprova.", False)
        self._mostra_bilanciamento()
        if self.vu.massimo and any(m > -59.9 for m in self.vu.massimo):
            nomi = ["L", "R"] if len(self.vu.massimo) == 2 else ["1"]
            self.lbl_massimi.setText("Picco massimo: " + " · ".join(
                "%s %s" % (n, _db_testo(m)) for n, m in zip(nomi, self.vu.massimo)))

    # ------------------------------------------------------------ bozze
    def _recupera_all_avvio(self):
        try:
            recuperate = bozze.recupera_interrotte(self.imp.cartella())
        except OSError:
            recuperate = []
        if recuperate:
            nomi = "\n".join("• %s (%s)" % (os.path.basename(b.cartella),
                                           bozze.durata_testo(b.dati.get("durata")))
                             for b in recuperate)
            QTimer.singleShot(300, lambda: QMessageBox.information(
                self, NOME_APP, "Il programma si era chiuso mentre registrava. "
                "Ho recuperato:\n\n%s" % nomi))

    def aggiorna_bozze(self):
        radice = self.imp.cartella()
        self.lbl_cartella.setText(bozze.cartella_bozze(radice))
        elenco = bozze.elenco(radice)
        self.tabella.setRowCount(len(elenco))
        for r, b in enumerate(elenco):
            d = b.dati
            data = d.get("creata", "").replace("T", " ")[:16]
            stato = bozze.STATI.get(b.stato, b.stato)
            if self.bozza is not None and os.path.normcase(b.cartella) == \
                    os.path.normcase(self.bozza.cartella):
                stato = "● in registrazione"
            valori = [data, b.nome or "—", bozze.durata_testo(d.get("durata")),
                      bozze.formato_testo(d), stato]
            for c, testo in enumerate(valori):
                it = QTableWidgetItem(testo)
                if c == 0:
                    it.setData(Qt.UserRole, b.cartella)
                self.tabella.setItem(r, c, it)
        self._selezione_bozze()

    def _bozza_selezionata(self):
        righe = self.tabella.selectionModel().selectedRows() if self.tabella.selectionModel() \
            else []
        if not righe:
            return None
        it = self.tabella.item(righe[0].row(), 0)
        return it.data(Qt.UserRole) if it else None

    def _selezione_bozze(self):
        c = self._bozza_selezionata()
        in_uso = c is not None and self.bozza is not None and \
            os.path.normcase(c) == os.path.normcase(self.bozza.cartella)
        self.btn_apri.setEnabled(c is not None)
        self.btn_cestino.setEnabled(c is not None and not in_uso)
        stato = ""
        if c is not None:
            try:
                stato = bozze.apri(c).stato
            except (OSError, ValueError):
                stato = "rovinata"
        self.btn_esporta.setEnabled(c is not None and not in_uso and stato != "rovinata")
        self.btn_ao.setEnabled(c is not None and not in_uso and stato != "rovinata")

    def _apri_cartella_bozza(self):
        c = self._bozza_selezionata()
        if c and os.path.isdir(c):
            QDesktopServices.openUrl(QUrl.fromLocalFile(c))

    def _esporta_bozza(self):
        c = self._bozza_selezionata()
        if not c or (self.bozza is not None and os.path.normcase(c) ==
                     os.path.normcase(self.bozza.cartella)):
            return
        try:
            b = bozze.apri(c)
            wavlive.leggi_info(b.wav)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, NOME_APP, "Non riesco a leggere la registrazione:\n%s" % e)
            return
        f = finestra_esporta.FinestraEsporta(b, self.imp, self)
        f.exec()
        self.aggiorna_bozze()

    def scegli_audiooptimizer(self):
        """Chiede dov'è AudioOptimizer e lo ricorda. Restituisce l'eseguibile o None."""
        if sys.platform == "darwin":
            p, _ = QFileDialog.getOpenFileName(self, "Dov'è AudioOptimizer?", "/Applications",
                                               "AudioOptimizer (*.app)")
        else:
            p, _ = QFileDialog.getOpenFileName(self, "Dov'è AudioOptimizer?",
                                               os.path.expanduser("~"),
                                               "AudioOptimizer (AudioOptimizer.exe)")
        e = audiooptimizer._eseguibile(p) if p else None
        if p and not e:
            QMessageBox.warning(self, NOME_APP, "Questo non è AudioOptimizer.")
        if e:
            self.imp.set("percorso_audiooptimizer", p)
        return e

    def _apri_in_audiooptimizer(self):
        c = self._bozza_selezionata()
        if not c or (self.bozza is not None and os.path.normcase(c) ==
                     os.path.normcase(self.bozza.cartella)):
            return
        b = bozze.apri(c)
        e = audiooptimizer.trova(self.imp.get("percorso_audiooptimizer"),
                                 aggiorna.cartella_programma())
        if e is None:
            r = QMessageBox.question(
                self, NOME_APP, "Non trovo AudioOptimizer sul computer.\n\nVuoi indicarmi dove "
                "l'hai messo? Se non ce l'hai, si scarica dalla sua pagina su GitHub "
                "(AudioLab-AudioOptimizer).", QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if r != QMessageBox.Yes:
                return
            e = self.scegli_audiooptimizer()
            if e is None:
                return
        try:
            audiooptimizer.apri(e, b.wav)
        except OSError as err:
            QMessageBox.warning(self, NOME_APP, "Non riesco ad avviare AudioOptimizer:\n%s" % err)
            return
        self.lbl_info.setText("Aperta in AudioOptimizer: %s" % (b.nome or
                                                               os.path.basename(b.cartella)))

    def _cestina_bozza(self):
        from PySide6.QtCore import QFile
        c = self._bozza_selezionata()
        if not c or (self.bozza is not None and os.path.normcase(c) ==
                     os.path.normcase(self.bozza.cartella)):
            return
        r = QMessageBox.question(self, NOME_APP, "Spostare nel cestino la bozza\n«%s»?\n\n"
                                 "Potrai recuperarla dal cestino." % os.path.basename(c),
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r != QMessageBox.Yes:
            return
        if not QFile.moveToTrash(c):
            QMessageBox.warning(self, NOME_APP, "Non riesco a spostarla nel cestino. "
                                "Puoi cancellarla a mano da Esplora file.")
        self.aggiorna_bozze()

    def _cambia_cartella(self):
        if self.reg.registra:
            return
        c = QFileDialog.getExistingDirectory(self, "Cartella di VinylRecord",
                                             self.imp.cartella())
        if c:
            self.imp.set("cartella", c)
            self.aggiorna_bozze()

    # ------------------------------------------------------------ aggiornamenti
    def _base_installata(self):
        try:
            return int(os.environ.get("VINYLRECORD_BASE", "0") or 0)
        except ValueError:
            return 0

    def _controllo_silenzioso(self):
        lav = Lavoro(aggiorna.controlla)
        lav.finito.connect(self._esito_silenzioso)
        self.lavoro_controllo = lav
        lav.avvia()

    def _esito_silenzioso(self, info):
        if aggiorna.versione_tupla(info["versione"]) > aggiorna.versione_tupla(VERSIONE) \
                and self.lavoro_aggiorna is None:
            self.btn_aggiorna.setText("Aggiorna ●")
            self.btn_aggiorna.setToolTip("È disponibile la versione %s" % info["versione"])

    def controlla_aggiornamenti(self):
        if self.reg.registra:
            QMessageBox.information(self, NOME_APP, "Ferma la registrazione prima di aggiornare.")
            return
        self.btn_aggiorna.setEnabled(False)
        self.btn_aggiorna.setText("Controllo…")
        lav = Lavoro(aggiorna.controlla)
        lav.finito.connect(self._esito_controllo)
        lav.errore.connect(self._errore_aggiornamento)
        self.lavoro_aggiorna = lav
        lav.avvia()

    def _fine_aggiornamento(self):
        self.lavoro_aggiorna = None
        self.btn_aggiorna.setEnabled(True)
        self.btn_aggiorna.setText("Aggiorna")

    def _errore_aggiornamento(self, messaggio):
        self._fine_aggiornamento()
        QMessageBox.warning(self, NOME_APP, messaggio)

    def _esito_controllo(self, info):
        self._fine_aggiornamento()
        nuova = info["versione"]
        if aggiorna.versione_tupla(nuova) <= aggiorna.versione_tupla(VERSIONE):
            QMessageBox.information(self, NOME_APP, "Hai già l'ultima versione (%s)." % VERSIONE)
            return
        base = self._base_installata()
        cartella = aggiorna.cartella_programma()
        if cartella is None:
            QMessageBox.information(self, NOME_APP, "È disponibile la versione %s.\n"
                                    "Stai usando il programma dal codice sorgente: "
                                    "aggiorna con git." % nuova)
            return
        if info["base_minima"] > base:
            box = QMessageBox(self)
            box.setWindowTitle(NOME_APP)
            box.setTextFormat(Qt.RichText)
            box.setText("È disponibile la versione <b>%s</b>, che richiede la <b>base %d</b> "
                        "(hai la base %d).<br><br>Scarica il pacchetto completo dalla pagina:<br>"
                        "<a href='%s'>%s</a>" % (nuova, info["base_minima"], base,
                                                 aggiorna.URL_PAGINA, aggiorna.URL_PAGINA))
            box.exec()
            return
        problema = aggiorna.problema_cartella(cartella)
        if problema:   # prima di scaricare: inutile scaricare se non si può installare
            QMessageBox.warning(self, NOME_APP, "È disponibile la versione %s, ma non si può "
                                "installare qui.\n\n%s" % (nuova, problema))
            return
        r = QMessageBox.question(self, NOME_APP, "È disponibile la versione %s (tu hai la %s).\n\n"
                                 "Scaricarla e installarla adesso? È meno di 1 MB." % (nuova, VERSIONE))
        if r != QMessageBox.Yes:
            return
        self.btn_aggiorna.setEnabled(False)
        self.btn_aggiorna.setText("Installo…")
        lav = Lavoro(aggiorna.scarica_e_installa, info["url_zip"], cartella)
        lav.finito.connect(self._installato)
        lav.errore.connect(self._errore_aggiornamento)
        self.lavoro_aggiorna = lav
        lav.avvia()

    def _installato(self, versione):
        self._fine_aggiornamento()
        r = QMessageBox.question(self, NOME_APP, "Versione %s installata.\n\n"
                                 "Riavviare adesso il programma per usarla?" % versione)
        if r == QMessageBox.Yes:
            self._riavvia = True
            self.close()

    # ------------------------------------------------------------ informazioni
    def mostra_info(self, scheda=0):
        cartella = os.path.dirname(os.path.abspath(__file__))
        d = finestra_info.FinestraInfo(self, VERSIONE, os.environ.get("VINYLRECORD_BASE", ""),
                                       self.imp, os.path.join(cartella, "icona_256.png"), scheda)
        d.tema_cambiato.connect(self._cambia_tema)
        d.cavo_cambiato.connect(self._dopo_il_cavo)
        d.exec()
        self.aggiorna_bozze()

    def _dopo_il_cavo(self):
        """AudioLab Cavo installato o tolto: Core Audio è ripartito, si rifà l'elenco delle
        sorgenti e si riapre l'ingresso."""
        self.riempi_sorgenti()
        self._cambio_sorgente()

    def _cambia_tema(self, scelta):
        app = QApplication.instance()
        if app is not None:
            tema.applica(app, scelta)
        self.update()

    # ------------------------------------------------------------ chiusura
    def closeEvent(self, ev):
        riavvia, self._riavvia = self._riavvia, False
        if self.reg.registra:
            r = QMessageBox.question(self, NOME_APP, "Stai registrando.\n"
                                     "Fermare la registrazione e chiudere?",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                ev.ignore()
                return
            self.ferma_registrazione()
        if getattr(self, "_auto", None) is not None:       # salvataggio automatico in corso
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self.aspetta_salvataggio()
            finally:
                QApplication.restoreOverrideCursor()
        self.timer_livelli.stop()
        self.timer_stato.stop()
        self.reg.chiudi()
        if riavvia:
            from PySide6.QtCore import QProcess
            QProcess.startDetached(sys.executable, [])
        ev.accept()


# ---------------------------------------------------------------- prove
def verifica(file_risultato):
    """Prova senza finestra (per la compilazione automatica): scrive, rilegge e
    ripara WAV nei due formati, poi controlla che la libreria audio con ASIO
    si carichi."""
    import tempfile
    import numpy as np
    righe = []
    try:
        sr = 96000
        t = np.arange(sr) / sr
        a = np.stack([0.5 * np.sin(2 * np.pi * 440 * t)] * 2, axis=1).astype(np.float32)
        cartella = tempfile.mkdtemp()
        for formato in wavlive.FORMATI_REGISTRAZIONE:
            p = os.path.join(cartella, "prova_%s.wav" % formato)
            w = wavlive.WavLive(p, sr, 2, formato)
            for k in range(0, sr, 512):
                w.scrivi(a[k:k + 512])
            w.chiudi()
            b, _ = wavlive.leggi(p)
            errore = float(np.max(np.abs(b - a)))
            righe.append("%s: %d campioni, errore max %.2g" % (formato, len(b), errore))
            if len(b) != sr or errore > 1e-6:
                raise RuntimeError("WAV %s sbagliato" % formato)
            with open(p, "r+b") as f:     # intestazione "rotta" come dopo un crash
                f.seek(4)
                f.write(b"\0\0\0\0")
            if wavlive.ripara(p) != sr:
                raise RuntimeError("riparazione %s non riuscita" % formato)
        import soundfile
        for cont, fmt, sr_o in (("flac", "pcm24", None), ("aiff", "float32", None),
                                ("mp3", "mp3", esporta.FREQ_CD)):
            uscita = os.path.join(cartella, "prova.%s" % cont)
            esporta.esporta(p, uscita, fmt, sr_o, contenitore=cont, titolo="Prova")
            i = soundfile.info(uscita)
            righe.append("%s: %s %s %d Hz %.2f s" % (cont, i.format, i.subtype, i.samplerate,
                                                     i.duration))
            if abs(i.duration - 1.0) > 0.05:
                raise RuntimeError("%s sbagliato" % cont)
        cd = os.path.join(cartella, "prova_cd.wav")
        r = esporta.esporta(p, cd, "pcm16", esporta.FREQ_CD, True, seme=1)
        b, sr_cd = wavlive.leggi(cd)
        ampiezza = float(np.sqrt(2) * b[sr_cd // 4:-sr_cd // 4, 0].std())
        righe.append("copia CD: %d campioni a %d Hz, ampiezza %.4f" % (len(b), sr_cd, ampiezza))
        if sr_cd != 44100 or abs(len(b) - 44100) > 1 or abs(ampiezza - 0.5) > 0.001 or \
                r["tagliati"]:
            raise RuntimeError("copia CD sbagliata")
        m = dispositivi.sd()
        if m is None:
            raise RuntimeError("sounddevice: %s" % dispositivi.errore_libreria())
        righe.append("sounddevice %s, PortAudio: %s" % (m.__version__, m._libname))
        righe.append("driver: %s" % ", ".join(a["name"] for a in m.query_hostapis()))
        if sys.platform == "win32" and "asio" not in str(m._libname).lower():
            raise RuntimeError("PortAudio senza ASIO")
        if sys.platform in ("win32", "darwin"):
            if not cattura.disponibile():
                raise RuntimeError("%s non parte (%s)" % (cattura.NOME_EXE, cattura.problema()))
            righe.append("vr_cattura: %s" % cattura.percorso())
            righe.append("vr_cattura sessioni: %s" % cattura.sessioni())
            righe.append("vr_cattura uscite: %s" % cattura.uscite())
            inf = cattura.info()
            righe.append("vr_cattura info: %s" % inf)
            if "non parte" in str(inf.get("errore", "")) or "non risponde" in str(
                    inf.get("errore", "")):
                raise RuntimeError("vr_cattura non funziona")
        righe.append("ok")
    except Exception as e:
        righe.append("errore: %s" % e)
    with open(file_risultato, "w", encoding="utf-8") as f:
        f.write("\n".join(righe) + "\n")


def prova_finestra(file_risultato, file_immagine=None):
    """Prova della finestra (per la compilazione automatica): la crea, la mostra
    per un attimo e ne salva un'immagine."""
    app = QApplication.instance() or QApplication(sys.argv)
    tema.applica(app)
    f = Finestra()
    f.show()
    for _ in range(20):
        app.processEvents()
    if file_immagine:
        f.grab().save(file_immagine)
    f.close()
    with open(file_risultato, "w", encoding="utf-8") as out:
        out.write("finestra %dx%d\nok\n" % (f.width(), f.height()))


def icona_programma():
    """Icona della finestra (file icona_*.png accanto a questo file)."""
    cartella = os.path.dirname(os.path.abspath(__file__))
    icona = QIcon()
    for s in (16, 32, 48, 256):
        f = os.path.join(cartella, "icona_%d.png" % s)
        if os.path.isfile(f):
            icona.addFile(f)
    return icona


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--verifica":
        verifica(sys.argv[2])
        return
    if len(sys.argv) >= 3 and sys.argv[1] == "--prova-finestra":
        prova_finestra(sys.argv[2], sys.argv[3] if len(sys.argv) >= 4 else None)
        return
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(NOME_APP)
    icona = icona_programma()
    if not icona.isNull():
        app.setWindowIcon(icona)
    tema.applica(app, impostazioni.Impostazioni().get("tema"))
    f = Finestra()

    def cambio_tema(*_):
        if f.imp.get("tema") == "auto":
            tema.applica(app, "auto")
            f.update()

    try:
        QGuiApplication.styleHints().colorSchemeChanged.connect(cambio_tema)
    except Exception:
        pass
    f.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
