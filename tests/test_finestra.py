"""Prova della finestra senza schede audio (come sul computer della compilazione)."""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import dispositivi  # noqa: E402
import impostazioni  # noqa: E402
import main  # noqa: E402
import tema  # noqa: E402


def _finestra(tmp_path, monkeypatch, driver=()):
    monkeypatch.setattr(dispositivi, "elenco_driver", lambda: list(driver))
    monkeypatch.setattr(dispositivi, "errore_libreria", lambda: None)
    app = QApplication.instance() or QApplication([])
    tema.applica(app)
    q = QSettings(str(tmp_path / "imp.ini"), QSettings.IniFormat)
    imp = impostazioni.Impostazioni(q)
    imp.set("cartella", str(tmp_path))
    f = main.Finestra(imp)
    f.show()
    app.processEvents()
    return app, f


def test_senza_schede(tmp_path, monkeypatch):
    app, f = _finestra(tmp_path, monkeypatch)
    assert not f.btn_rec.isEnabled()
    assert "Nessuna scheda" in f.lbl_ingresso.text()
    f.close()


def test_registrazione_con_scheda_finta(tmp_path, monkeypatch):
    sys.path.insert(0, os.path.dirname(__file__))
    from test_registratore import SchedaFinta, _segnale
    import registratore
    import bozze
    monkeypatch.setattr(dispositivi, "elenco_schede", lambda i: [
        {"indice": 3, "nome": "Quantum finta", "ingressi": 2, "frequenza": 96000}])
    monkeypatch.setattr(dispositivi, "frequenze_possibili", lambda *a: [44100, 48000, 96000])
    reg = registratore.Registratore(lambda **p: SchedaFinta(_segnale(96000 * 30), **p))
    monkeypatch.setattr(registratore, "Registratore", lambda: reg)
    app, f = _finestra(tmp_path, monkeypatch, [(0, "Prova", "Prova")])
    assert f.btn_rec.isEnabled(), f.lbl_ingresso.text()
    assert f.cb_frequenza.currentData() == 96000
    f.btn_formato["float32"].click()
    f.ed_nome.setText("Prova lato A")
    f.btn_rec.click()
    assert reg.registra and not f.cb_driver.isEnabled()
    import time
    time.sleep(0.3)
    app.processEvents()
    f.btn_rec.click()
    assert not reg.registra and f.cb_driver.isEnabled()
    el = bozze.elenco(str(tmp_path))
    assert len(el) == 1 and el[0].stato == "completa" and el[0].dati["formato"] == "float32"
    assert el[0].dati["durata"] > 0
    assert f.tabella.rowCount() == 1
    f.close()
