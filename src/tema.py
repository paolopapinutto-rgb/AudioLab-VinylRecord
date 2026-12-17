"""Tema dell'interfaccia: chiaro o scuro automatico (segue il sistema), accento azzurro.

Stesso tema di AudioLab - AudioOptimizer, con in più il pulsante di registrazione."""

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPalette

SCURO = {
    "sfondo": "#15171b",
    "pannello": "#1e2127",
    "pannello2": "#272b32",
    "bordo": "#323740",
    "testo": "#e8eaed",
    "testo2": "#9aa2ad",
    "accento": "#2d9cff",
    "accento_hover": "#55b0ff",
    "accento_testo": "#ffffff",
    "verde": "#3ecf8e",
    "rosso": "#ff6166",
    "arancio": "#ffa043",
    "grigio_curva": "#8a929e",
    "griglia": "#2a2e35",
    "grafico": "#181a1f",
}

CHIARO = {
    "sfondo": "#f2f4f7",
    "pannello": "#ffffff",
    "pannello2": "#eef1f5",
    "bordo": "#dce1e7",
    "testo": "#1c2228",
    "testo2": "#67717d",
    "accento": "#1a8cff",
    "accento_hover": "#3d9eff",
    "accento_testo": "#ffffff",
    "verde": "#16a86a",
    "rosso": "#e5484d",
    "arancio": "#ef8a22",
    "grigio_curva": "#8b939e",
    "griglia": "#e7ebf0",
    "grafico": "#fbfcfd",
}

_attuale = dict(SCURO)


def colori():
    return _attuale


def colore(nome):
    return QColor(_attuale[nome])


def scuro_di_sistema():
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        return False


def _foglio_stile(c):
    return """
    QWidget { color: %(testo)s; }
    QMainWindow, QWidget#radice { background: %(sfondo)s; }
    QFrame#scheda { background: %(pannello)s; border: 1px solid %(bordo)s; border-radius: 12px; }
    QLabel { background: transparent; }
    QWidget#trasparente, QScrollArea#trasparente { background: transparent; }
    QScrollArea#trasparente > QWidget > QWidget { background: transparent; }
    QScrollBar:vertical { background: transparent; width: 8px; margin: 4px 2px; }
    QScrollBar::handle:vertical { background: %(bordo)s; border-radius: 3px; min-height: 30px; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
    QLabel#titolo { font-size: 20px; font-weight: 700; }
    QLabel#sottotitolo { color: %(testo2)s; font-size: 12px; letter-spacing: 1px; }
    QLabel#sezione { font-size: 13px; font-weight: 600; }
    QLabel#etichetta { color: %(testo2)s; font-size: 11px; }
    QLabel#display { font-size: 20px; font-weight: 600; }
    QLabel#percentuale { font-size: 26px; font-weight: 700; color: %(accento)s; }
    QLabel#percentuale:disabled { color: %(testo2)s; }
    QLabel#nomefile { font-size: 14px; font-weight: 600; }
    QLabel#avviso { color: %(arancio)s; }
    QLabel#controlli { color: %(arancio)s; font-size: 12px; }
    QLabel#crediti { font-size: 12px; }
    QDialog { background: %(sfondo)s; }
    QLabel#limiter { color: %(testo)s; font-size: 12px; }
    QLabel#stato { color: %(testo2)s; padding: 2px 4px; }
    QLabel#tempo { font-size: 15px; font-weight: 600; min-width: 110px; }
    QPushButton#play {
        background: %(pannello2)s; border: 2px solid %(accento)s; color: %(accento)s;
        font-weight: 700; border-radius: 18px; padding: 8px 18px;
    }
    QPushButton#play:checked { background: %(accento)s; color: %(accento_testo)s; }
    QPushButton#play:disabled { border-color: %(bordo)s; color: %(testo2)s; }
    QCheckBox { spacing: 8px; }
    QCheckBox:disabled { color: %(testo2)s; }
    QCheckBox::indicator {
        width: 16px; height: 16px; border-radius: 4px;
        border: 1px solid %(bordo)s; background: %(pannello2)s;
    }
    QCheckBox::indicator:checked { background: %(accento)s; border-color: %(accento)s; }

    QPushButton {
        background: %(pannello2)s; border: 1px solid %(bordo)s; border-radius: 8px;
        padding: 8px 16px; font-weight: 500;
    }
    QPushButton:hover { border-color: %(accento)s; }
    QPushButton:pressed { background: %(bordo)s; }
    QPushButton:disabled { color: %(testo2)s; background: %(pannello)s; border-color: %(bordo)s; }
    QPushButton#primario {
        background: %(accento)s; color: %(accento_testo)s; border: none;
        font-weight: 700; padding: 10px 22px;
    }
    QPushButton#primario:hover { background: %(accento_hover)s; }
    QPushButton#primario:disabled { background: %(bordo)s; color: %(testo2)s; }
    QPushButton#segmento { border-radius: 0px; padding: 7px 14px; }
    QPushButton#piccolo { padding: 5px 12px; border-radius: 14px; font-size: 12px; }
    QPushButton#segmento:checked {
        background: %(accento)s; color: %(accento_testo)s; border-color: %(accento)s;
    }
    QPushButton#segmento_primo { border-top-left-radius: 8px; border-bottom-left-radius: 8px; }
    QPushButton#segmento_ultimo { border-top-right-radius: 8px; border-bottom-right-radius: 8px; }

    QTabWidget::pane { border: none; }
    QTabBar::tab {
        background: transparent; color: %(testo2)s; padding: 8px 18px; margin-right: 4px;
        border-radius: 8px; font-weight: 600;
    }
    QTabBar::tab:selected { background: %(accento)s; color: %(accento_testo)s; }
    QTabBar::tab:hover:!selected { background: %(pannello2)s; color: %(testo)s; }

    /* schede delle regolazioni: linguette classiche attaccate al riquadro */
    QTabWidget#regolazioni::pane {
        border: 1px solid %(bordo)s; border-radius: 8px; border-top-left-radius: 0;
        background: %(sfondo)s; top: -1px;
    }
    QTabWidget#regolazioni QTabBar::tab {
        background: %(pannello2)s; color: %(testo2)s; font-weight: 600; font-size: 12px;
        padding: 7px 6px; margin-right: 2px; min-width: 20px;
        border: 1px solid %(bordo)s; border-bottom: none;
        border-radius: 0; border-top-left-radius: 7px; border-top-right-radius: 7px;
    }
    QTabWidget#regolazioni QTabBar::tab:last { margin-right: 0; }
    QTabWidget#regolazioni QTabBar::tab:selected {
        background: %(sfondo)s; color: %(accento)s; border-color: %(bordo)s;
    }
    QTabWidget#regolazioni QTabBar::tab:hover:!selected { background: %(bordo)s; color: %(testo)s; }

    QFrame#separatore { background: %(bordo)s; border: none; }
    QDoubleSpinBox, QSpinBox {
        background: %(pannello2)s; border: 1px solid %(bordo)s; border-radius: 8px;
        padding: 6px 8px;
    }
    QDoubleSpinBox:hover, QSpinBox:hover { border-color: %(accento)s; }
    QDoubleSpinBox:disabled, QSpinBox:disabled { color: %(testo2)s; }
    QComboBox {
        background: %(pannello2)s; border: 1px solid %(bordo)s; border-radius: 8px;
        padding: 7px 12px; min-width: 120px;
    }
    QComboBox:hover { border-color: %(accento)s; }
    QComboBox QAbstractItemView {
        background: %(pannello)s; border: 1px solid %(bordo)s;
        selection-background-color: %(accento)s; selection-color: %(accento_testo)s;
    }

    QSlider::groove:horizontal { height: 6px; background: %(bordo)s; border-radius: 3px; }
    QSlider::sub-page:horizontal { background: %(accento)s; border-radius: 3px; }
    QSlider::handle:horizontal {
        background: %(accento_testo)s; border: 3px solid %(accento)s;
        width: 14px; height: 14px; margin: -7px 0; border-radius: 10px;
    }
    QSlider::handle:horizontal:hover { background: %(accento)s; }
    QSlider::handle:horizontal:disabled { border-color: %(bordo)s; }
    QSlider::sub-page:horizontal:disabled { background: %(bordo)s; }

    QTableWidget {
        background: %(pannello)s; border: none; gridline-color: %(bordo)s;
        alternate-background-color: %(pannello2)s;
    }
    QTableWidget::item { padding: 4px 8px; border-bottom: 1px solid %(bordo)s; }
    QHeaderView::section {
        background: transparent; color: %(testo2)s; border: none; padding: 4px 8px;
        border-bottom: 1px solid %(bordo)s; font-weight: 600;
    }
    QProgressBar {
        background: %(pannello2)s; border: 1px solid %(bordo)s; border-radius: 8px;
        height: 18px; text-align: center;
    }
    QProgressBar::chunk { background: %(accento)s; border-radius: 7px; }
    QToolTip {
        background: %(pannello)s; color: %(testo)s; border: 1px solid %(bordo)s;
        padding: 4px 6px; border-radius: 6px;
    }
    QMessageBox { background: %(pannello)s; }
    QLineEdit {
        background: %(pannello2)s; border: 1px solid %(bordo)s; border-radius: 8px;
        padding: 7px 10px;
    }
    QLineEdit:hover, QLineEdit:focus { border-color: %(accento)s; }
    QLineEdit:disabled { color: %(testo2)s; }
    QLabel#ok { color: %(verde)s; }
    QLabel#errore { color: %(rosso)s; }
    QLabel#cronometro { font-size: 30px; font-weight: 700; }
    QPushButton#rec {
        background: %(pannello2)s; border: 2px solid %(rosso)s; color: %(rosso)s;
        font-size: 16px; font-weight: 700; border-radius: 24px; padding: 12px 30px;
    }
    QPushButton#rec:hover { background: %(pannello)s; }
    QPushButton#rec:checked { background: %(rosso)s; color: #ffffff; }
    QPushButton#rec:disabled { border-color: %(bordo)s; color: %(testo2)s; }
    """ % c


def applica(app, modo="auto"):
    """Applica il tema: "auto" segue il sistema, oppure "chiaro" / "scuro"."""
    global _attuale
    scuro = scuro_di_sistema() if modo not in ("chiaro", "scuro") else modo == "scuro"
    c = SCURO if scuro else CHIARO
    _attuale = dict(c)

    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(c["sfondo"]))
    pal.setColor(QPalette.WindowText, QColor(c["testo"]))
    pal.setColor(QPalette.Base, QColor(c["pannello"]))
    pal.setColor(QPalette.AlternateBase, QColor(c["pannello2"]))
    pal.setColor(QPalette.Text, QColor(c["testo"]))
    pal.setColor(QPalette.Button, QColor(c["pannello2"]))
    pal.setColor(QPalette.ButtonText, QColor(c["testo"]))
    pal.setColor(QPalette.Highlight, QColor(c["accento"]))
    pal.setColor(QPalette.HighlightedText, QColor(c["accento_testo"]))
    pal.setColor(QPalette.ToolTipBase, QColor(c["pannello"]))
    pal.setColor(QPalette.ToolTipText, QColor(c["testo"]))
    pal.setColor(QPalette.PlaceholderText, QColor(c["testo2"]))
    for ruolo in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, ruolo, QColor(c["testo2"]))
    app.setPalette(pal)

    font = QFont("Segoe UI" if sys.platform == "win32" else app.font().family())
    font.setPointSize(10 if sys.platform == "win32" else 13)
    app.setFont(font)
    app.setStyleSheet(_foglio_stile(c))
