"""Indicatore di livello (picchi in dBFS) con tenuta del picco e spia di clip."""

import time

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QFont, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

import tema

MIN_DB = -60.0
SCALA = (0, -3, -6, -9, -12, -18, -24, -30, -40, -50, -60)
CADUTA_DB_S = 24.0      # velocità di discesa della barra
TENUTA_S = 1.5          # quanto resta fermo il segno del picco


class Vu(QWidget):
    clip_azzerati = Signal()

    def __init__(self, canali=2, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Clic sulle spie CLIP per spegnerle")
        self.imposta_canali(canali)

    def imposta_canali(self, n):
        self.n = max(1, int(n))
        self.livello = [MIN_DB] * self.n
        self.tenuta = [MIN_DB] * self.n
        self.t_tenuta = [0.0] * self.n
        self.massimo = [MIN_DB] * self.n     # picco più alto dall'ultimo azzeramento
        self.clip = [False] * self.n
        self.azzera_bilanciamento()
        self._ultimo = time.monotonic()
        self.setFixedHeight(8 + self.n * 34 - 12 + 6 + 24)
        self.update()

    def spento(self):
        self.imposta_canali(self.n)

    def azzera_massimi(self):
        self.massimo = [MIN_DB] * self.n
        self.clip = [False] * self.n
        self.azzera_bilanciamento()
        self.update()

    # ---------------- bilanciamento: media sulla musica da quando si è azzerato
    def azzera_bilanciamento(self):
        self.energia = [0.0] * self.n
        self.frame_musica = 0

    def aggiungi_energia(self, somma, frame):
        if somma is None or not frame or len(somma) != self.n:
            return
        self.energia = [a + float(b) for a, b in zip(self.energia, somma)]
        self.frame_musica += int(frame)

    def differenza_db(self):
        """Destro meno sinistro in dB (positivo: destro più forte); None se non stereo
        o se non c'è ancora musica."""
        import math
        if self.n != 2 or self.frame_musica == 0 or min(self.energia) <= 0:
            return None
        return 10.0 * math.log10(self.energia[1] / self.energia[0])

    def aggiorna(self, picchi_db, clip):
        ora = time.monotonic()
        dt = ora - self._ultimo
        self._ultimo = ora
        for i in range(self.n):
            p = max(MIN_DB, float(picchi_db[i])) if i < len(picchi_db) else MIN_DB
            self.livello[i] = max(p, self.livello[i] - CADUTA_DB_S * dt)
            if p >= self.tenuta[i] or ora - self.t_tenuta[i] > TENUTA_S:
                self.tenuta[i] = p
                self.t_tenuta[i] = ora
            self.massimo[i] = max(self.massimo[i], p)
            if i < len(clip) and clip[i]:
                self.clip[i] = True
        self.update()

    # ------------------------------------------------------------
    def _x(self, db, x0, larg):
        f = (max(MIN_DB, min(0.0, db)) - MIN_DB) / -MIN_DB
        return x0 + f * larg

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        sx, dx = 26, 66                    # spazio per "L/R" a sinistra e CLIP a destra
        x0, larg = sx, w - sx - dx
        alt_barra = 22
        gap = 12
        y0 = 8
        font = QFont(self.font())
        font.setPointSizeF(max(7.0, font.pointSizeF() - 1))
        p.setFont(font)
        nomi = ["L", "R"] if self.n == 2 else [str(i + 1) for i in range(self.n)]
        for i in range(self.n):
            y = y0 + i * (alt_barra + gap)
            fondo = QRectF(x0, y, larg, alt_barra)
            p.setPen(Qt.NoPen)
            p.setBrush(tema.colore("pannello2"))
            p.drawRoundedRect(fondo, 5, 5)
            # barra in tre zone di colore
            liv = self.livello[i]
            for da, a, nome in ((MIN_DB, -12.0, "verde"), (-12.0, -3.0, "arancio"),
                                (-3.0, 0.0, "rosso")):
                if liv <= da:
                    break
                xa, xb = self._x(da, x0, larg), self._x(min(liv, a), x0, larg)
                p.setBrush(tema.colore(nome))
                p.drawRect(QRectF(xa, y + 3, max(0.0, xb - xa), alt_barra - 6))
            # segno del picco
            if self.tenuta[i] > MIN_DB:
                xt = self._x(self.tenuta[i], x0, larg)
                p.setBrush(tema.colore("testo"))
                p.drawRect(QRectF(xt - 1, y + 2, 2, alt_barra - 4))
            p.setPen(tema.colore("testo2"))
            p.drawText(QRectF(0, y, sx - 6, alt_barra), Qt.AlignRight | Qt.AlignVCenter, nomi[i])
            # spia clip
            spia = QRectF(w - dx + 10, y + 1, dx - 12, alt_barra - 2)
            p.setPen(Qt.NoPen)
            p.setBrush(tema.colore("rosso") if self.clip[i] else tema.colore("pannello2"))
            p.drawRoundedRect(spia, 5, 5)
            p.setPen(tema.colore("accento_testo") if self.clip[i] else tema.colore("testo2"))
            p.drawText(spia, Qt.AlignCenter, "CLIP")
        # scala in dB
        y = y0 + self.n * (alt_barra + gap) - gap + 6
        for db in SCALA:
            x = self._x(db, x0, larg)
            p.setPen(QPen(tema.colore("bordo"), 1))
            p.drawLine(int(x), int(y), int(x), int(y + 4))
            p.setPen(tema.colore("testo2"))
            p.drawText(QRectF(x - 20, y + 5, 40, 16), Qt.AlignCenter, str(db))
        p.end()

    def mousePressEvent(self, ev):
        if ev.position().x() >= self.width() - 66:
            self.azzera_massimi()
            self.clip_azzerati.emit()
        super().mousePressEvent(ev)
