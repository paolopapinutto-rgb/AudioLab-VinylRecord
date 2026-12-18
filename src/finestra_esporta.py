"""Finestra «Esporta»: crea il master e/o la copia CD 16 bit / 44,1 kHz di una bozza.

Formati: WAV, FLAC, AIFF e MP3 320 kbps. Il lavoro gira in un thread a parte; la finestra legge l'avanzamento con un
timer, così l'interfaccia resta libera e si può annullare.
"""

import datetime
import os
import threading

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QSizePolicy, QFileDialog, QHBoxLayout,
                               QLabel, QProgressBar, QPushButton, QVBoxLayout)

import bozze
import esporta
import wavlive


class FinestraEsporta(QDialog):
    def __init__(self, bozza, imp, parent=None):
        super().__init__(parent)
        self.bozza = bozza
        self.imp = imp
        self._thread = None
        self._annulla = False
        self._frazione = 0.0
        self._passo = ""
        self._risultato = None
        self._fatte = None          # scelte dell'ultima esportazione riuscita
        d = bozza.dati
        self.setWindowTitle("Esporta")
        self.setMinimumWidth(580)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(10)

        t = QLabel(bozza.nome or os.path.basename(bozza.cartella))
        t.setObjectName("nomefile")
        t.setWordWrap(True)
        v.addWidget(t)
        info = QLabel("Registrazione: %s · %s" % (bozze.formato_testo(d),
                                                 bozze.durata_testo(d.get("durata"))))
        info.setObjectName("etichetta")
        v.addWidget(info)

        # master
        self.chk_master = QCheckBox("Master, a %s kHz come la registrazione" %
                                    ("%g" % (d["frequenza"] / 1000.0)).replace(".", ","))
        self.chk_master.setChecked(imp.get("esporta_master"))
        v.addWidget(self.chk_master)
        riga = QHBoxLayout()
        riga.setContentsMargins(26, 0, 0, 0)
        riga.setSpacing(0)
        self.gruppo = QButtonGroup(self)
        self.btn_fmt = {}
        voluto = imp.get("formato_master") or d.get("formato", "pcm24")
        for k, (chiave, testo) in enumerate((("pcm24", "24 bit"), ("float32", "32 bit float"))):
            b = QPushButton(testo)
            b.setCheckable(True)
            b.setObjectName("segmento")
            b.setStyleSheet("border-top-left-radius: 8px; border-bottom-left-radius: 8px;"
                            if k == 0 else
                            "border-top-right-radius: 8px; border-bottom-right-radius: 8px;")
            b.setChecked(chiave == voluto)
            self.gruppo.addButton(b)
            self.btn_fmt[chiave] = b
            riga.addWidget(b)
        riga.addSpacing(10)
        self.cb_master = self._combo_contenitore(("wav", "flac", "aiff"),
                                                 imp.get("contenitore_master"))
        riga.addWidget(self.cb_master)
        riga.addSpacing(12)
        self.lbl_copia = QLabel("")
        self.lbl_copia.setObjectName("etichetta")
        self.lbl_copia.setWordWrap(True)
        riga.addWidget(self.lbl_copia)
        riga.addStretch(1)
        v.addLayout(riga)

        # copia CD
        self.chk_cd = QCheckBox("Copia CD: 16 bit / 44,1 kHz con dither")
        self.chk_cd.setChecked(imp.get("esporta_cd"))
        self.chk_cd.setToolTip("Ricampionamento di alta qualità (piatto fino a 20 kHz) e dither "
                               "TPDF, che evita la distorsione sulle parti piano e sulle "
                               "sfumature.")
        riga_cd = QHBoxLayout()
        riga_cd.setSpacing(10)
        riga_cd.addWidget(self.chk_cd)
        self.cb_cd = self._combo_contenitore(("wav", "flac", "aiff"), imp.get("contenitore_cd"))
        riga_cd.addWidget(self.cb_cd)
        riga_cd.addStretch(1)
        v.addLayout(riga_cd)

        # MP3
        self.chk_mp3 = QCheckBox("MP3 320 kbps (44,1 kHz), per telefono, chiavetta e auto")
        self.chk_mp3.setChecked(imp.get("esporta_mp3"))
        v.addWidget(self.chk_mp3)

        # cartella
        riga = QHBoxLayout()
        self.lbl_cartella = QLabel(imp.cartella_esporta())
        self.lbl_cartella.setObjectName("etichetta")
        self.lbl_cartella.setWordWrap(True)
        self.lbl_cartella.setTextInteractionFlags(Qt.TextSelectableByMouse)
        riga.addWidget(self.lbl_cartella, 1)
        self.btn_cartella = QPushButton("Cambia…")
        self.btn_cartella.setObjectName("piccolo")
        self.btn_cartella.clicked.connect(self._cambia_cartella)
        riga.addWidget(self.btn_cartella)
        v.addLayout(riga)

        self.barra = QProgressBar()
        self.barra.setRange(0, 1000)
        self.barra.setTextVisible(False)
        self.barra.setVisible(False)
        v.addWidget(self.barra)
        self.lbl_stato = QLabel("")
        self.lbl_stato.setWordWrap(True)
        self.lbl_stato.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.lbl_stato)

        pulsanti = QHBoxLayout()
        self.btn_apri = QPushButton("Apri cartella")
        self.btn_apri.setVisible(False)
        self.btn_apri.clicked.connect(self._apri_cartella)
        pulsanti.addWidget(self.btn_apri)
        pulsanti.addStretch(1)
        self.btn_chiudi = QPushButton("Chiudi")
        self.btn_chiudi.clicked.connect(self._chiudi_o_annulla)
        pulsanti.addWidget(self.btn_chiudi)
        self.btn_esporta = QPushButton("Esporta")
        self.btn_esporta.setObjectName("primario")
        self.btn_esporta.setDefault(True)
        self.btn_esporta.clicked.connect(self.avvia)
        pulsanti.addWidget(self.btn_esporta)
        v.addLayout(pulsanti)

        for w in (self.chk_master, self.chk_cd, self.chk_mp3):
            w.toggled.connect(self._aggiorna)
        for cb in (self.cb_master, self.cb_cd):
            cb.currentIndexChanged.connect(self._aggiorna)
        self.gruppo.buttonClicked.connect(self._aggiorna)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._controlla)
        self._aggiorna()

    # ------------------------------------------------------------
    def _combo_contenitore(self, chiavi, voluto):
        cb = QComboBox()
        cb.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        cb.setFixedWidth(100)
        for k in chiavi:
            cb.addItem(esporta.CONTENITORI[k][2], k)
        i = cb.findData(voluto)
        cb.setCurrentIndex(max(0, i))
        return cb

    def formato_master_effettivo(self):
        """Formato del master nel contenitore scelto (il FLAC non ha 32 bit float)."""
        return esporta.formato_ammesso(self.cb_master.currentData(), self.formato_master())

    def formato_master(self):
        for k, b in self.btn_fmt.items():
            if b.isChecked():
                return k
        return "pcm24"

    def _aggiorna(self, *_):
        libero = self._thread is None
        flac = self.cb_master.currentData() == "flac"
        for k, b in self.btn_fmt.items():
            b.setEnabled(self.chk_master.isChecked() and libero and not (flac and k == "float32"))
        self.cb_master.setEnabled(self.chk_master.isChecked() and libero)
        self.cb_cd.setEnabled(self.chk_cd.isChecked() and libero)
        self.chk_mp3.setEnabled(libero)
        effettivo = self.formato_master_effettivo()
        registrato = self.bozza.dati.get("formato")
        if flac and self.formato_master() == "float32":
            testo = "il FLAC arriva a 24 bit"
        elif self.cb_master.currentData() == "wav" and effettivo == registrato:
            testo = "copia identica della registrazione"
        elif effettivo == registrato:
            testo = "stessi campioni della registrazione"
        else:
            testo = "convertito dal %s" % wavlive.FORMATI.get(registrato, ("", "", "?"))[2]
        self.lbl_copia.setText(testo)
        qualcosa = (self.chk_master.isChecked() or self.chk_cd.isChecked() or
                    self.chk_mp3.isChecked())
        gia_fatto = self._fatte is not None
        uguali = gia_fatto and self._scelte() == self._fatte
        self.btn_esporta.setEnabled(self._thread is None and qualcosa and not uguali)
        # dopo un'esportazione il pulsante principale diventa Chiudi; "Esporta di
        # nuovo" si accende solo se si cambia qualche scelta
        self.btn_esporta.setText("Esporta di nuovo" if gia_fatto else "Esporta")
        self._principale(self.btn_chiudi if gia_fatto else self.btn_esporta,
                         self.btn_esporta if gia_fatto else self.btn_chiudi)

    def _scelte(self):
        return (self.chk_master.isChecked(), self.formato_master_effettivo(),
                self.cb_master.currentData(), self.chk_cd.isChecked(), self.cb_cd.currentData(),
                self.chk_mp3.isChecked(), self.lbl_cartella.text())

    def _principale(self, primo, secondo):
        if primo.objectName() == "primario":
            return
        primo.setObjectName("primario")
        secondo.setObjectName("")
        for b in (primo, secondo):
            b.setDefault(b is primo)
            b.style().unpolish(b)
            b.style().polish(b)

    def _cambia_cartella(self):
        c = QFileDialog.getExistingDirectory(self, "Cartella dei file esportati",
                                             self.lbl_cartella.text())
        if c:
            self.imp.set("cartella_esporta", c)
            self.lbl_cartella.setText(c)
            self._aggiorna()

    def _apri_cartella(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.lbl_cartella.text()))

    # ------------------------------------------------------------ lavoro
    def avvia(self):
        cartella = self.lbl_cartella.text()
        try:
            os.makedirs(cartella, exist_ok=True)
        except OSError as e:
            self._stato("Non riesco a creare la cartella: %s" % e, False)
            return
        master = self.formato_master() if self.chk_master.isChecked() else None
        self.imp.set("esporta_master", self.chk_master.isChecked())
        self.imp.set("esporta_cd", self.chk_cd.isChecked())
        self.imp.set("esporta_mp3", self.chk_mp3.isChecked())
        self.imp.set("contenitore_master", self.cb_master.currentData())
        self.imp.set("contenitore_cd", self.cb_cd.currentData())
        self.imp.set("formato_master", self.formato_master())
        da_fare = esporta.lavori(self.bozza, cartella, master, self.chk_cd.isChecked(),
                                 self.cb_master.currentData(), self.cb_cd.currentData(),
                                 self.chk_mp3.isChecked())
        for lav in da_fare:
            lav["percorso"] = esporta.nome_libero(lav["percorso"])
        self._annulla = False
        self._frazione = 0.0
        self._risultato = None
        self._scelte_in_corso = self._scelte()
        self._thread = threading.Thread(target=self._lavora, args=(da_fare,), daemon=True)
        for w in (self.chk_master, self.chk_cd, self.chk_mp3, self.cb_master, self.cb_cd,
                  self.btn_cartella):
            w.setEnabled(False)
        self.btn_apri.setVisible(False)
        self.btn_chiudi.setText("Annulla")
        self.barra.setValue(0)
        self.barra.setVisible(True)
        self._stato("", True)
        self._thread.start()
        self._aggiorna()
        self.timer.start(100)

    def _lavora(self, da_fare):
        fatti = []
        try:
            for i, lav in enumerate(da_fare):
                self._passo = {"master": "Master", "cd": "Copia CD", "mp3": "MP3"}[lav["tipo"]] + \
                    " (%d di %d)" % (i + 1, len(da_fare))

                def avanza(f, i=i):
                    self._frazione = (i + f) / len(da_fare)
                r = esporta.esporta(self.bozza.wav, lav["percorso"], lav["formato"], lav["sr"],
                                    lav["dither"], avanza, lambda: self._annulla,
                                    contenitore=lav["contenitore"], titolo=lav["titolo"])
                fatti.append(dict(lav, **r))
            self._risultato = ("ok", fatti)
        except esporta.Annullato:
            self._risultato = ("annullato", fatti)
        except Exception as e:  # disco pieno, file in uso…
            self._risultato = ("errore", fatti, e)

    def _controlla(self):
        self.barra.setValue(int(self._frazione * 1000))
        if self._risultato is None:
            self._stato("%s… %d%%" % (self._passo, int(self._frazione * 100)), True)
            return
        self.timer.stop()
        self._thread = None
        esito, fatti = self._risultato[0], self._risultato[1]
        if fatti:
            self._annota(fatti)
        righe = []
        for f in fatti:
            riga = "✓ %s" % os.path.basename(f["percorso"])
            if f.get("tagliati"):
                riga += "\n   attenzione: %d campioni sopra 0 dBFS sono stati tagliati" % \
                    f["tagliati"]
            righe.append(riga)
        if esito == "ok":
            self._fatte = self._scelte_in_corso
            self._stato("Fatto.\n" + "\n".join(righe), True)
        elif esito == "annullato":
            self._stato("Annullato." + ("\nGià esportati:\n" + "\n".join(righe) if righe else ""),
                        False)
        else:
            self._stato("Errore: %s%s" % (self._risultato[2], "\nGià esportati:\n" +
                                          "\n".join(righe) if righe else ""), False)
        self.barra.setVisible(esito == "ok")
        self.btn_apri.setVisible(bool(fatti))
        self.adjustSize()
        self.btn_chiudi.setText("Chiudi")
        for w in (self.chk_master, self.chk_cd, self.btn_cartella):
            w.setEnabled(True)
        self._aggiorna()

    def _annota(self, fatti):
        """Ricorda nella bozza i file esportati."""
        elenco = list(self.bozza.dati.get("esportazioni", []))
        quando = datetime.datetime.now().isoformat(timespec="seconds")
        for f in fatti:
            elenco.append({"tipo": f["tipo"], "file": f["percorso"], "data": quando})
        try:
            self.bozza.aggiorna(esportazioni=elenco)
        except OSError:
            pass

    def _stato(self, testo, ok):
        self.lbl_stato.setObjectName("" if ok else "errore")
        self.lbl_stato.setText(testo)
        self.lbl_stato.style().unpolish(self.lbl_stato)
        self.lbl_stato.style().polish(self.lbl_stato)

    def _chiudi_o_annulla(self):
        if self._thread is not None:
            self._annulla = True
            self._stato("Annullo…", False)
        else:
            self.accept()

    def closeEvent(self, ev):
        if self._thread is not None:
            self._annulla = True
            self._thread.join(timeout=30)
            self._thread = None
            self.timer.stop()
        ev.accept()

    def reject(self):   # tasto Esc
        if self._thread is not None:
            self._chiudi_o_annulla()
            return
        super().reject()

    def aspetta(self, secondi=60):
        """Per le prove: attende la fine del lavoro."""
        import time
        fine = time.time() + secondi
        while self._thread is not None and time.time() < fine:
            from PySide6.QtWidgets import QApplication
            QApplication.processEvents()
            time.sleep(0.02)
            if self._risultato is not None:
                self._controlla()
