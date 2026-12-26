"""Finestra Informazioni (versione, guida PDF, crediti, licenza) e Impostazioni (tema, cartelle)."""

import os
import sys

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QTabWidget, QVBoxLayout, QWidget,
)

URL_GITHUB = "https://github.com/paolopapinutto-rgb/AudioLab-VinylRecord"
NOME_GUIDA = "Guida_VinylRecord.pdf"

CREDITI = [
    ("Qt / PySide6", "interfaccia", "LGPL", "https://www.qt.io/qt-for-python"),
    ("NumPy", "calcolo", "BSD", "https://numpy.org"),
    ("SciPy", "ricampionamento della copia CD", "BSD", "https://scipy.org"),
    ("sounddevice", "ingressi audio", "MIT", "https://python-sounddevice.readthedocs.io"),
    ("PortAudio", "driver ASIO, WASAPI, Core Audio", "MIT", "https://www.portaudio.com"),
    ("BlackHole (Existential Audio)", "codice di partenza di AudioLab Cavo, Mac", "GPL-3.0",
     "https://github.com/ExistentialAudio/BlackHole"),
]


def percorso_guida():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), NOME_GUIDA)
    return p if os.path.isfile(p) else None


def apri_guida():
    p = percorso_guida()
    if p:
        QDesktopServices.openUrl(QUrl.fromLocalFile(p))
    return p is not None


def _label(testo, nome=None, a_capo=True):
    l = QLabel(testo)
    if nome:
        l.setObjectName(nome)
    l.setWordWrap(a_capo)
    return l


def _separatore():
    f = QFrame()
    f.setObjectName("separatore")
    f.setFixedHeight(1)
    return f


class FinestraInfo(QDialog):
    """Due schede: Informazioni e Impostazioni."""

    tema_cambiato = Signal(str)
    cavo_cambiato = Signal()

    def __init__(self, parent, versione, base, impostazioni, icona_png=None, scheda=0):
        super().__init__(parent)
        self.setWindowTitle("VinylRecord · Informazioni")
        # misura fissa minima: con i testi a capo Qt calcolerebbe un'altezza troppo bassa
        self.setMinimumSize(600, 820 if sys.platform == "darwin" else 660)   # Mac: c'è AudioLab Cavo
        self.imp = impostazioni
        schede = QTabWidget()
        schede.setDocumentMode(True)
        schede.addTab(self._informazioni(versione, base, icona_png), "Informazioni")
        schede.addTab(self._impostazioni(), "Impostazioni")
        schede.setCurrentIndex(scheda)
        chiudi = QPushButton("Chiudi")
        chiudi.setObjectName("primario")
        chiudi.clicked.connect(self.accept)
        basso = QHBoxLayout()
        basso.addStretch(1)
        basso.addWidget(chiudi)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.addWidget(schede, 1)
        lay.addLayout(basso)

    # ------------------------------------------------------------------
    def _informazioni(self, versione, base, icona_png):
        testa = QHBoxLayout()
        if icona_png and os.path.isfile(icona_png):
            img = QLabel()
            img.setPixmap(QPixmap(icona_png).scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            testa.addWidget(img)
            testa.addSpacing(12)
        nomi = QVBoxLayout()
        nomi.setSpacing(2)
        nomi.addWidget(_label("AUDIOLAB", "sottotitolo"))
        nomi.addWidget(_label("VinylRecord", "titolo"))
        testo_v = "Versione %s" % versione
        if base:
            testo_v += "  ·  base %s" % base
        nomi.addWidget(_label(testo_v, "etichetta"))
        testa.addLayout(nomi, 1)

        descr = _label("Registrazione dei dischi in vinile, stabile e senza progetti da salvare: "
                       "l'audio viene scritto sul disco mentre registri. Poi esporti il master e la "
                       "copia CD. Per il restauro e il suono c'è AudioOptimizer.")

        self.btn_guida = QPushButton("Apri la guida (PDF)")
        self.btn_guida.setObjectName("primario")
        self.btn_guida.clicked.connect(apri_guida)
        if not percorso_guida():
            self.btn_guida.setEnabled(False)
            self.btn_guida.setToolTip("La guida arriva con un prossimo aggiornamento")
        btn_github = QPushButton("Pagina su GitHub")
        btn_github.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(URL_GITHUB)))
        pulsanti = QHBoxLayout()
        pulsanti.addWidget(self.btn_guida)
        pulsanti.addWidget(btn_github)
        pulsanti.addStretch(1)

        import tema
        col = tema.colori()["accento"]
        crediti = "<br>".join(
            "<b>%s</b> — %s · %s · <a style='color:%s; text-decoration:none' href='%s'>sito</a>"
            % (n, a, l, col, u) for n, a, l, u in CREDITI)
        lbl_crediti = _label(crediti)
        lbl_crediti.setTextFormat(Qt.RichText)
        lbl_crediti.setOpenExternalLinks(True)
        lbl_crediti.setObjectName("crediti")

        licenza = _label("Licenza GPL-3.0. Puoi usare, studiare, modificare e ridistribuire il programma; "
                         "chi distribuisce versioni modificate deve pubblicarne anche il codice. "
                         "ASIO è un marchio di Steinberg Media Technologies GmbH.",
                         "etichetta")

        lay = QVBoxLayout()
        lay.setContentsMargins(4, 14, 4, 6)
        lay.setSpacing(12)
        lay.addLayout(testa)
        lay.addWidget(descr)
        lay.addLayout(pulsanti)
        lay.addWidget(_separatore())
        lay.addWidget(_label("Realizzato con", "sezione"))
        lay.addWidget(lbl_crediti)
        lay.addWidget(_separatore())
        lay.addWidget(licenza)
        lay.addStretch(1)
        w = QWidget()
        w.setLayout(lay)
        return w

    # ------------------------------------------------------------------
    def _impostazioni(self):
        imp = self.imp
        lay = QVBoxLayout()
        lay.setContentsMargins(4, 14, 4, 6)
        lay.setSpacing(10)

        lay.addWidget(_label("Aspetto", "sezione"))
        lay.addWidget(_label("TEMA", "etichetta"))
        self.gruppo_tema = QButtonGroup(self)
        riga = QHBoxLayout()
        riga.setSpacing(0)
        voci = [("auto", "Automatico"), ("chiaro", "Chiaro"), ("scuro", "Scuro")]
        for i, (k, t) in enumerate(voci):
            b = QPushButton(t)
            b.setCheckable(True)
            b.setObjectName("segmento")
            b.setProperty("chiave", k)
            if i == 0:
                b.setStyleSheet("border-top-left-radius: 8px; border-bottom-left-radius: 8px;")
            if i == len(voci) - 1:
                b.setStyleSheet("border-top-right-radius: 8px; border-bottom-right-radius: 8px;")
            b.setChecked(imp.get("tema") == k)
            self.gruppo_tema.addButton(b)
            riga.addWidget(b, 1)
        lay.addLayout(riga)
        lay.addWidget(_label("Automatico segue l'impostazione chiaro/scuro del sistema (sui Mac "
                             "con macOS 10.15 resta chiaro: scegli Scuro a mano).", "etichetta"))
        self.gruppo_tema.buttonClicked.connect(self._tema)

        lay.addWidget(_separatore())
        lay.addWidget(_label("Aggiornamenti", "sezione"))
        self.chk_aggiorna = QCheckBox("Controlla gli aggiornamenti all'avvio (si collega a GitHub)")
        self.chk_aggiorna.setChecked(imp.get("controlla_aggiornamenti"))
        self.chk_aggiorna.toggled.connect(lambda v: imp.set("controlla_aggiornamenti", bool(v)))
        lay.addWidget(self.chk_aggiorna)
        lay.addWidget(_label("Se c'è una versione nuova, il pulsante Aggiorna in alto si segna con "
                             "un pallino. Non si installa niente senza chiedertelo.", "etichetta"))

        lay.addWidget(_separatore())
        lay.addWidget(_label("AudioOptimizer", "sezione"))
        import audiooptimizer
        import aggiorna
        trovato = audiooptimizer.trova(imp.get("percorso_audiooptimizer"),
                                       aggiorna.cartella_programma())
        riga_ao = QHBoxLayout()
        self.lbl_ao = _label(trovato or "Non trovato: indicalo con «Cambia…».", "etichetta")
        riga_ao.addWidget(self.lbl_ao, 1)
        b = QPushButton("Cambia…")
        b.setObjectName("piccolo")
        b.clicked.connect(self._cambia_ao)
        riga_ao.addWidget(b)
        lay.addLayout(riga_ao)

        if sys.platform == "darwin":
            lay.addWidget(_separatore())
            lay.addWidget(_label("AudioLab Cavo", "sezione"))
            riga_c = QHBoxLayout()
            self.lbl_cavo = _label("", "etichetta")
            riga_c.addWidget(self.lbl_cavo, 1)
            self.btn_cavo = QPushButton("")
            self.btn_cavo.setObjectName("piccolo")
            self.btn_cavo.clicked.connect(self._installa_cavo)
            riga_c.addWidget(self.btn_cavo)
            lay.addLayout(riga_c)
            lay.addWidget(_label("Cavo audio virtuale per registrare il suono del Mac (sorgente «Suono "
                                 "del Mac con AudioLab Cavo»). Serve sui Mac con macOS più vecchio "
                                 "della 14.2; sugli altri basta «Suono del Mac». Chiede la password "
                                 "di amministratore. Fatto dal codice di BlackHole (GPL-3.0).",
                                 "etichetta"))
            self._stato_cavo()

        lay.addWidget(_separatore())
        lay.addWidget(_label("Cartelle", "sezione"))
        lay.addWidget(_label("Bozze: %s" % os.path.join(imp.cartella(), "Bozze"), "etichetta"))
        lay.addWidget(_label("Esportati: %s" % imp.cartella_esporta(), "etichetta"))
        lay.addWidget(_label("Si cambiano con «Cambia cartella…» sotto le bozze e nella finestra "
                             "Esporta.", "etichetta"))
        lay.addWidget(_separatore())
        lay.addWidget(_label("Salvataggio automatico", "sezione"))
        import esporta
        riga_s = QHBoxLayout()
        riga_s.addWidget(_label("Alla fine di ogni registrazione salva anche in:", "etichetta"))
        self.cb_salva = QComboBox()
        for chiave, testo in esporta.SALVA_AUTO.items():
            self.cb_salva.addItem(testo, chiave)
        self.cb_salva.setCurrentIndex(max(0, self.cb_salva.findData(imp.get("salva_auto"))))
        self.cb_salva.currentIndexChanged.connect(self._cambia_salva)
        riga_s.addWidget(self.cb_salva, 1)
        lay.addLayout(riga_s)
        self.chk_salva_solo = QCheckBox("Tieni solo il file salvato (la bozza va nel cestino)")
        self.chk_salva_solo.setChecked(imp.get("salva_auto_solo"))
        self.chk_salva_solo.toggled.connect(lambda v: imp.set("salva_auto_solo", bool(v)))
        lay.addWidget(self.chk_salva_solo)
        lay.addWidget(_label("Il file va nella cartella Esportati appena premi Stop. La bozza (il WAV "
                             "che si scrive mentre registri) protegge la registrazione se il computer "
                             "si blocca e si può riesportare senza perdite.", "etichetta"))
        self._cambia_salva()

        lay.addWidget(_separatore())
        lay.addWidget(_label("Le impostazioni restano sul tuo computer (registro di Windows o "
                             "preferenze del Mac).", "etichetta"))
        lay.addStretch(1)
        w = QWidget()
        w.setLayout(lay)
        area = QScrollArea()          # se lo schermo è basso si scorre invece di schiacciare
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setWidget(w)
        return area

    def _cambia_salva(self, *_):
        scelta = self.cb_salva.currentData() or ""
        self.imp.set("salva_auto", scelta)
        self.chk_salva_solo.setEnabled(bool(scelta))

    def _stato_cavo(self, messaggio=None):
        import cattura
        installato = cattura.cavo_installato()
        testo = "Installato" if installato else "Non installato"
        if messaggio:
            testo += " · " + messaggio
        self.lbl_cavo.setText(testo)
        self.btn_cavo.setText("Togli…" if installato else "Installa…")
        registra = getattr(getattr(self.parent(), "reg", None), "registra", False)
        self.btn_cavo.setEnabled(not registra and (installato or cattura.zip_cavo() is not None))
        if registra:
            self.btn_cavo.setToolTip("Prima ferma la registrazione")

    def _installa_cavo(self):
        """Installa o toglie il cavo. Core Audio riparte: l'ingresso aperto si chiude prima
        e si riapre dopo (lo fa la finestra principale con cavo_cambiato)."""
        import cattura
        from PySide6.QtWidgets import QApplication
        genitore = self.parent()
        if genitore is not None and hasattr(genitore, "reg"):
            genitore.reg.chiudi()
        installa = not cattura.cavo_installato()
        self.lbl_cavo.setText("Inserisci la password nella finestra di macOS…")
        self.btn_cavo.setEnabled(False)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        QApplication.processEvents()
        try:
            ok, msg = cattura.installa_cavo(installa)
        finally:
            QApplication.restoreOverrideCursor()
        if not ok and msg == "annullato":
            msg = "annullato"
        elif not ok:
            msg = "errore: " + msg
        self._stato_cavo(msg)
        self.cavo_cambiato.emit()

    def _cambia_ao(self):
        genitore = self.parent()
        if genitore is not None and hasattr(genitore, "scegli_audiooptimizer"):
            e = genitore.scegli_audiooptimizer()
            if e:
                self.lbl_ao.setText(e)

    def _tema(self, b):
        k = b.property("chiave")
        self.imp.set("tema", k)
        self.tema_cambiato.emit(k)
