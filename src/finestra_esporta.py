"""Finestra «Esporta»: crea il master e/o la copia CD 16 bit / 44,1 kHz di una bozza.

Formati: WAV, FLAC, AIFF e MP3 320 kbps. Con la spunta «Bilancia i canali» i file esportati
escono con il canale più forte abbassato (la bozza non cambia). Il lavoro gira in un thread a parte; la finestra legge l'avanzamento con un
timer, così l'interfaccia resta libera e si può annullare.
"""

import datetime
import os
import threading

from PySide6.QtCore import QLocale, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDoubleSpinBox,
                               QSizePolicy, QFileDialog, QHBoxLayout, QLabel, QProgressBar,
                               QPushButton, QVBoxLayout)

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
        self._misura = None         # thread della misura del bilanciamento
        self._esito_misura = None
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

        # bilanciamento dei canali (solo nei file esportati; la bozza resta com'è)
        stereo = d.get("canali", 2) == 2
        b = float(d.get("bilanciamento", 0.0) or 0.0)
        riga_b = QHBoxLayout()
        riga_b.setSpacing(10)
        self.chk_bil = QCheckBox("Bilancia i canali:")
        self.chk_bil.setChecked(stereo and bool(d.get("bilancia", False)))
        self.chk_bil.setEnabled(stereo)
        self.chk_bil.setToolTip("Abbassa il canale più forte nei file esportati. La "
                                "registrazione nella bozza non viene toccata.")
        riga_b.addWidget(self.chk_bil)
        self.cb_lato = QComboBox()
        self.cb_lato.addItem("abbassa il sinistro", -1)
        self.cb_lato.addItem("abbassa il destro", 1)
        self.cb_lato.setCurrentIndex(1 if b > 0 else 0)
        riga_b.addWidget(self.cb_lato)
        self.spin_bil = QDoubleSpinBox()
        self.spin_bil.setLocale(QLocale(QLocale.Italian, QLocale.Italy))   # virgola
        self.spin_bil.setDecimals(1)
        self.spin_bil.setRange(0.0, 6.0)
        self.spin_bil.setSingleStep(0.1)
        self.spin_bil.setSuffix(" dB")
        self.spin_bil.setValue(abs(b))
        riga_b.addWidget(self.spin_bil)
        self.btn_misura = QPushButton("Misura")
        self.btn_misura.setObjectName("piccolo")
        self.btn_misura.setToolTip("Confronta il livello medio dei due canali sulla musica "
                                   "(le pause non contano) e propone la correzione.")
        self.btn_misura.clicked.connect(self.misura)
        riga_b.addWidget(self.btn_misura)
        riga_b.addStretch(1)
        v.addLayout(riga_b)
        self.lbl_misura = QLabel("" if stereo else "La registrazione è mono: niente da bilanciare.")
        self.lbl_misura.setObjectName("etichetta")
        self.lbl_misura.setWordWrap(True)
        self.lbl_misura.setContentsMargins(26, 0, 0, 0)
        if stereo and d.get("misura_bilanciamento"):
            self.lbl_misura.setText(self._testo_misura(d["misura_bilanciamento"]))
        v.addWidget(self.lbl_misura)
        self._stereo = stereo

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

        for w in (self.chk_master, self.chk_cd, self.chk_mp3, self.chk_bil):
            w.toggled.connect(self._aggiorna)
        self.spin_bil.valueChanged.connect(self._aggiorna)
        for cb in (self.cb_master, self.cb_cd, self.cb_lato):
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

    def bilanciamento(self):
        """dB da applicare: > 0 abbassa il destro, < 0 il sinistro, 0 se spento."""
        if not (self._stereo and self.chk_bil.isChecked()):
            return 0.0
        return round(self.spin_bil.value(), 1) * self.cb_lato.currentData()

    @staticmethod
    def _testo_misura(m):
        diff = m["differenza_db"]
        if abs(diff) < 0.05:
            return "Misurato: i due canali sono uguali."
        return ("Misurato: il %s è più forte di %s dB (sinistro %s, destro %s dB RMS)." % (
            "destro" if diff > 0 else "sinistro", ("%.1f" % abs(diff)).replace(".", ","),
            ("%.1f" % m["sinistro_db"]).replace(".", ","),
            ("%.1f" % m["destro_db"]).replace(".", ",")))

    def _aggiorna(self, *_):
        libero = self._thread is None and self._misura is None
        flac = self.cb_master.currentData() == "flac"
        for k, b in self.btn_fmt.items():
            b.setEnabled(self.chk_master.isChecked() and libero and not (flac and k == "float32"))
        self.cb_master.setEnabled(self.chk_master.isChecked() and libero)
        self.cb_cd.setEnabled(self.chk_cd.isChecked() and libero)
        self.chk_mp3.setEnabled(libero)
        self.chk_bil.setEnabled(libero and self._stereo)
        for w in (self.cb_lato, self.spin_bil):
            w.setEnabled(libero and self._stereo and self.chk_bil.isChecked())
        self.btn_misura.setEnabled(libero and self._stereo)
        effettivo = self.formato_master_effettivo()
        registrato = self.bozza.dati.get("formato")
        if flac and self.formato_master() == "float32":
            testo = "il FLAC arriva a 24 bit"
        elif self.bilanciamento():
            testo = "con i canali bilanciati"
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
        self.btn_esporta.setEnabled(libero and qualcosa and not uguali)
        # dopo un'esportazione il pulsante principale diventa Chiudi; "Esporta di
        # nuovo" si accende solo se si cambia qualche scelta
        self.btn_esporta.setText("Esporta di nuovo" if gia_fatto else "Esporta")
        self._principale(self.btn_chiudi if gia_fatto else self.btn_esporta,
                         self.btn_esporta if gia_fatto else self.btn_chiudi)

    def _scelte(self):
        return (self.chk_master.isChecked(), self.formato_master_effettivo(),
                self.cb_master.currentData(), self.chk_cd.isChecked(), self.cb_cd.currentData(),
                self.chk_mp3.isChecked(), self.lbl_cartella.text(), self.bilanciamento())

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

    # ------------------------------------------------------------ misura
    def misura(self):
        if self._thread is not None or self._misura is not None:
            return
        self._annulla = False
        self._frazione = 0.0
        self._esito_misura = None

        def lavora():
            def avanza(f):
                self._frazione = f
            try:
                self._esito_misura = ("ok", esporta.misura_bilanciamento(
                    self.bozza.wav, avanza, lambda: self._annulla))
            except esporta.Annullato:
                self._esito_misura = ("annullato", None)
            except Exception as e:
                self._esito_misura = ("errore", e)

        self._misura = threading.Thread(target=lavora, daemon=True)
        self.barra.setValue(0)
        self.barra.setVisible(True)
        self.btn_chiudi.setText("Annulla")
        self._misura.start()
        self._aggiorna()
        self.timer_misura = QTimer(self)
        self.timer_misura.timeout.connect(self._controlla_misura)
        self.timer_misura.start(100)

    def _controlla_misura(self):
        self.barra.setValue(int(self._frazione * 1000))
        if self._esito_misura is None:
            self.lbl_misura.setText("Misuro… %d%%" % int(self._frazione * 100))
            return
        self.timer_misura.stop()
        self._misura = None
        self.barra.setVisible(False)
        self.btn_chiudi.setText("Chiudi")
        esito, m = self._esito_misura
        if esito == "ok" and m is None:
            self.lbl_misura.setText("Non c'è abbastanza musica da misurare.")
        elif esito == "ok":
            diff = round(m["differenza_db"], 1)
            self.lbl_misura.setText(self._testo_misura(m))
            self.cb_lato.setCurrentIndex(1 if diff > 0 else 0)
            self.spin_bil.setValue(min(6.0, abs(diff)))
            self.chk_bil.setChecked(abs(diff) >= 0.1)
            try:
                self.bozza.aggiorna(misura_bilanciamento=m, bilanciamento=self.bilanciamento(),
                                    bilancia=self.chk_bil.isChecked())
            except OSError:
                pass
        elif esito == "annullato":
            self.lbl_misura.setText("Misura annullata.")
        else:
            self.lbl_misura.setText("Errore nella misura: %s" % m)
        self._aggiorna()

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
        bil = self.bilanciamento()
        if self._stereo:
            try:
                self.bozza.aggiorna(bilancia=self.chk_bil.isChecked(),
                                    bilanciamento=round(self.spin_bil.value(), 1) *
                                    self.cb_lato.currentData())
            except OSError:
                pass
        da_fare = esporta.lavori(self.bozza, cartella, master, self.chk_cd.isChecked(),
                                 self.cb_master.currentData(), self.cb_cd.currentData(),
                                 self.chk_mp3.isChecked())
        for lav in da_fare:
            lav["percorso"] = esporta.nome_libero(lav["percorso"])
        self._annulla = False
        self._frazione = 0.0
        self._risultato = None
        self._scelte_in_corso = self._scelte()
        self._thread = threading.Thread(target=self._lavora, args=(da_fare, bil), daemon=True)
        for w in (self.chk_master, self.chk_cd, self.chk_mp3, self.cb_master, self.cb_cd,
                  self.btn_cartella, self.chk_bil, self.cb_lato, self.spin_bil, self.btn_misura):
            w.setEnabled(False)
        self.btn_apri.setVisible(False)
        self.btn_chiudi.setText("Annulla")
        self.barra.setValue(0)
        self.barra.setVisible(True)
        self._stato("", True)
        self._thread.start()
        self._aggiorna()
        self.timer.start(100)

    def _lavora(self, da_fare, bilanciamento=0.0):
        fatti = []
        try:
            for i, lav in enumerate(da_fare):
                self._passo = {"master": "Master", "cd": "Copia CD", "mp3": "MP3"}[lav["tipo"]] + \
                    " (%d di %d)" % (i + 1, len(da_fare))

                def avanza(f, i=i):
                    self._frazione = (i + f) / len(da_fare)
                r = esporta.esporta(self.bozza.wav, lav["percorso"], lav["formato"], lav["sr"],
                                    lav["dither"], avanza, lambda: self._annulla,
                                    contenitore=lav["contenitore"], titolo=lav["titolo"],
                                    bilanciamento=bilanciamento)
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
        if self._thread is None:      # già chiuso (il timer e aspetta() insieme)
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
        if self._misura is not None:
            self._annulla = True
            return
        if self._thread is not None:
            self._annulla = True
            self._stato("Annullo…", False)
        else:
            self.accept()

    def closeEvent(self, ev):
        if self._misura is not None:
            self._annulla = True
            self._misura.join(timeout=30)
            self._misura = None
            self.timer_misura.stop()
        if self._thread is not None:
            self._annulla = True
            self._thread.join(timeout=30)
            self._thread = None
            self.timer.stop()
        ev.accept()

    def reject(self):   # tasto Esc
        if self._thread is not None or self._misura is not None:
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

    def aspetta_misura(self, secondi=60):
        """Per le prove: attende la fine della misura."""
        import time
        from PySide6.QtWidgets import QApplication
        fine = time.time() + secondi
        while self._misura is not None and time.time() < fine:
            QApplication.processEvents()
            time.sleep(0.02)
            if self._esito_misura is not None:
                self._controlla_misura()
