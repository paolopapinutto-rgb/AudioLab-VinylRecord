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


def test_esporta_dalla_finestra(tmp_path, monkeypatch):
    import numpy as np
    import bozze
    import finestra_esporta
    import wavlive
    app, f = _finestra(tmp_path, monkeypatch)
    b = bozze.nuova(str(tmp_path), "Lato A", 96000, "pcm24", 2)
    w = wavlive.WavLive(b.wav, 96000, 2, "pcm24")
    w.scrivi(np.zeros((96000, 2), dtype=np.float32))
    w.chiudi()
    b.aggiorna(stato="completa", durata=1.0)
    f.aggiorna_bozze()
    f.tabella.selectRow(0)
    assert f.btn_esporta.isEnabled()
    d = finestra_esporta.FinestraEsporta(bozze.apri(b.cartella), f.imp, f)
    assert d.lbl_copia.text() == "copia identica della registrazione"
    d.avvia()
    d.aspetta()
    assert "Fatto" in d.lbl_stato.text(), d.lbl_stato.text()
    usciti = sorted(os.listdir(f.imp.cartella_esporta()))
    assert usciti == ["Lato A - CD 16bit 44,1 kHz.wav", "Lato A - master 24bit 96 kHz.wav"]
    assert len(bozze.apri(b.cartella).dati["esportazioni"]) == 2
    # dopo l'esportazione: Chiudi è il pulsante principale, niente doppioni
    assert d.btn_chiudi.objectName() == "primario" and d.btn_chiudi.isDefault()
    assert d.btn_esporta.text() == "Esporta di nuovo" and not d.btn_esporta.isEnabled()
    d.btn_fmt["float32"].click()
    assert d.btn_esporta.isEnabled()
    d.btn_fmt["pcm24"].click()
    assert not d.btn_esporta.isEnabled()
    d.chk_cd.setChecked(False)
    assert d.btn_esporta.isEnabled()
    d.close()
    f.close()


def test_pausa_e_scarta(tmp_path, monkeypatch):
    sys.path.insert(0, os.path.dirname(__file__))
    import time
    from PySide6.QtWidgets import QMessageBox
    from test_registratore import SchedaFinta, _segnale
    import registratore
    import bozze
    monkeypatch.setattr(dispositivi, "elenco_schede", lambda i: [
        {"indice": 3, "nome": "Quantum finta", "ingressi": 2, "frequenza": 96000}])
    monkeypatch.setattr(dispositivi, "frequenze_possibili", lambda *a: [96000])
    reg = registratore.Registratore(lambda **p: SchedaFinta(_segnale(96000 * 30), **p))
    monkeypatch.setattr(registratore, "Registratore", lambda: reg)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    app, f = _finestra(tmp_path, monkeypatch, [(0, "Prova", "Prova")])
    assert not f.btn_pausa.isEnabled() and not f.btn_scarta.isEnabled()
    f.btn_rec.click()
    assert f.btn_pausa.isEnabled() and f.btn_scarta.isEnabled()
    time.sleep(0.1)
    f.btn_pausa.click()
    assert reg.in_pausa and f.btn_pausa.text().endswith("Riprendi")
    f._aggiorna_stato()
    assert "In pausa" in f.lbl_info.text()
    f.btn_pausa.click()
    assert not reg.in_pausa
    cartella = f.bozza.cartella
    assert len(bozze.apri(cartella).dati["pause"]) == 1
    f.btn_scarta.click()
    assert not reg.registra and not os.path.exists(cartella)
    assert not f.btn_pausa.isEnabled()
    assert bozze.elenco(str(tmp_path)) == []
    f.close()


def test_finestra_info(tmp_path, monkeypatch):
    import finestra_info
    from PySide6.QtGui import QDesktopServices
    aperti = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda u: aperti.append(u.toString()))
    app, f = _finestra(tmp_path, monkeypatch)
    assert f.btn_info.text().endswith("Informazioni")
    d = finestra_info.FinestraInfo(f, main.VERSIONE, "2", f.imp)
    assert d.btn_guida.isEnabled()                   # la guida PDF è accanto al programma
    d.btn_guida.click()
    assert aperti and aperti[0].endswith("Guida_VinylRecord.pdf")
    temi = []
    d.tema_cambiato.connect(temi.append)
    for b in d.gruppo_tema.buttons():
        if b.property("chiave") == "scuro":
            b.click()
    assert temi == ["scuro"] and f.imp.get("tema") == "scuro"
    d.close()
    f.close()


def test_sorgente_suono_del_computer(tmp_path, monkeypatch):
    sys.path.insert(0, os.path.dirname(__file__))
    import cattura
    import bozze
    import time
    from test_cattura import FINTO
    monkeypatch.setattr(cattura, "disponibile", lambda: True)
    monkeypatch.setattr(cattura, "_comando", lambda *a: [sys.executable, FINTO] + list(a))
    monkeypatch.setattr(cattura, "_SENZA_FINESTRA", 0)
    app, f = _finestra(tmp_path, monkeypatch)
    k = f.cb_sorgente.findData("sistema")
    assert k > 0
    f.cb_sorgente.setCurrentIndex(k)
    assert f.btn_rec.isEnabled(), f.lbl_ingresso.text()
    assert ("suono del Mac" if cattura.MAC else "suono del computer") in f.lbl_ingresso.text()
    assert f.cb_frequenza.currentData() == 48000 and not f.cb_driver.isEnabled()
    f.btn_rec.click()
    fine = time.time() + 10
    while f.reg.stato_registrazione()[0] < 0.2 and time.time() < fine:
        time.sleep(0.05)
    f.btn_rec.click()
    el = bozze.elenco(str(tmp_path))
    assert len(el) == 1 and el[0].dati["sorgente"] == "suono del computer"
    assert el[0].dati["frequenza"] == 48000 and el[0].dati["durata"] > 0
    assert not f.cb_driver.isEnabled()      # dopo la registrazione restano bloccati
    assert f.imp.get("sorgente") == "sistema"
    f.cb_sorgente.setCurrentIndex(0)
    assert f.cb_driver.isEnabled()
    f.close()


def test_sorgente_singola_app(tmp_path, monkeypatch):
    sys.path.insert(0, os.path.dirname(__file__))
    import cattura
    import bozze
    import time
    from test_cattura import FINTO
    monkeypatch.setattr(cattura, "disponibile", lambda: True)
    monkeypatch.setattr(cattura, "_comando", lambda *a: [sys.executable, FINTO] + list(a))
    monkeypatch.setattr(cattura, "_SENZA_FINESTRA", 0)
    app, f = _finestra(tmp_path, monkeypatch)
    testi = [f.cb_sorgente.itemText(i) for i in range(f.cb_sorgente.count())]
    assert testi[:4] == ["Scheda audio (ingressi)",
                         "Suono del Mac (tutto)" if cattura.MAC else "Suono del computer (tutto)",
                         "App: Spotify",
                         "App: Google Chrome (ferma)"]
    assert testi[4:] == (["Suono del Mac con AudioLab Cavo: installalo da Informazioni → "
                          "Impostazioni"] if cattura.MAC else [])
    f.cb_sorgente.setCurrentIndex(2)
    assert f.btn_rec.isEnabled(), f.lbl_ingresso.text()
    assert "app Spotify" in f.lbl_ingresso.text()
    assert f.reg.stream.comando == ("app", "4242")
    assert f.imp.get("sorgente") == "app:spotify.exe"
    f.btn_rec.click()
    fine = time.time() + 10
    while f.reg.stato_registrazione()[0] < 0.2 and time.time() < fine:
        time.sleep(0.05)
    f.btn_rec.click()
    el = bozze.elenco(str(tmp_path))
    assert el[0].dati["sorgente"] == "app: Spotify"
    # Chrome non suona: il finto risponde «app non trovata», niente blocchi
    f.cb_sorgente.setCurrentIndex(3)
    assert not f.btn_rec.isEnabled() and "non trovata" in f.lbl_ingresso.text()
    f.close()
    # alla riapertura torna sull'app scelta
    f.imp.set("sorgente", "app:spotify.exe")
    f2 = main.Finestra(f.imp)
    assert f2.cb_sorgente.currentText() == "App: Spotify" and f2.btn_rec.isEnabled()
    f2.close()


def test_windows_10_senza_app(tmp_path, monkeypatch):
    sys.path.insert(0, os.path.dirname(__file__))
    import cattura
    from test_cattura import FINTO
    monkeypatch.setattr(cattura, "disponibile", lambda: True)
    monkeypatch.setattr(cattura, "_comando", lambda *a: [sys.executable, FINTO] + [
        "sessioni10" if a and a[0] == "sessioni" else x for x in a])
    monkeypatch.setattr(cattura, "_SENZA_FINESTRA", 0)
    monkeypatch.setattr(cattura, "MAC", False)      # prova del comportamento di Windows
    app, f = _finestra(tmp_path, monkeypatch)
    ultimo = f.cb_sorgente.count() - 1
    assert f.cb_sorgente.itemText(ultimo) == "Singole app: servono Windows 11"
    assert not f.cb_sorgente.model().item(ultimo).isEnabled()
    f.close()


def test_apri_in_audiooptimizer(tmp_path, monkeypatch):
    import numpy as np
    import audiooptimizer
    import bozze
    import wavlive
    aperti = []
    monkeypatch.setattr(audiooptimizer, "trova", lambda *a: "/finto/AudioOptimizer.exe")
    monkeypatch.setattr(audiooptimizer, "apri", lambda e, f: aperti.append((e, f)))
    app, f = _finestra(tmp_path, monkeypatch)
    b = bozze.nuova(str(tmp_path), "Lato A", 96000, "pcm24", 2)
    w = wavlive.WavLive(b.wav, 96000, 2, "pcm24")
    w.scrivi(np.zeros((9600, 2), dtype=np.float32))
    w.chiudi()
    b.aggiorna(stato="completa", durata=0.1)
    f.aggiorna_bozze()
    assert not f.btn_ao.isEnabled()
    f.tabella.selectRow(0)
    assert f.btn_ao.isEnabled()
    f.btn_ao.click()
    assert aperti == [("/finto/AudioOptimizer.exe", b.wav)]
    assert "AudioOptimizer" in f.lbl_info.text()
    f.close()


def test_esporta_flac_e_mp3_dalla_finestra(tmp_path, monkeypatch):
    import numpy as np
    import bozze
    import finestra_esporta
    import wavlive
    app, f = _finestra(tmp_path, monkeypatch)
    b = bozze.nuova(str(tmp_path), "Lato C", 48000, "float32", 2)
    w = wavlive.WavLive(b.wav, 48000, 2, "float32")
    w.scrivi(np.zeros((48000, 2), dtype=np.float32))
    w.chiudi()
    b.aggiorna(stato="completa", durata=1.0)
    d = finestra_esporta.FinestraEsporta(bozze.apri(b.cartella), f.imp, f)
    d.cb_master.setCurrentIndex(d.cb_master.findData("flac"))
    assert not d.btn_fmt["float32"].isEnabled() and "24 bit" in d.lbl_copia.text()
    d.cb_cd.setCurrentIndex(d.cb_cd.findData("aiff"))
    d.chk_mp3.setChecked(True)
    d.avvia()
    d.aspetta()
    assert "Fatto" in d.lbl_stato.text(), d.lbl_stato.text()
    assert sorted(os.listdir(f.imp.cartella_esporta())) == [
        "Lato C - CD 16bit 44,1 kHz.aiff", "Lato C - MP3 320 kbps.mp3",
        "Lato C - master 24bit 48 kHz.flac"]
    assert f.imp.get("contenitore_master") == "flac" and f.imp.get("esporta_mp3")
    d.close()
    f.close()


def test_bilancia_dalla_finestra(tmp_path, monkeypatch):
    import numpy as np
    import bozze
    import finestra_esporta
    import wavlive
    app, f = _finestra(tmp_path, monkeypatch)
    b = bozze.nuova(str(tmp_path), "Lato D", 48000, "float32", 2)
    t = np.arange(48000 * 2) / 48000.0
    s = 0.2 * np.sin(2 * np.pi * 300 * t)
    x = np.stack([s, s * 10 ** (-1.2 / 20)], 1).astype(np.float32)   # sinistro +1,2 dB
    w = wavlive.WavLive(b.wav, 48000, 2, "float32")
    w.scrivi(x)
    w.chiudi()
    b.aggiorna(stato="completa", durata=2.0)
    d = finestra_esporta.FinestraEsporta(bozze.apri(b.cartella), f.imp, f)
    assert not d.chk_bil.isChecked() and not d.spin_bil.isEnabled()
    assert "copia identica" in d.lbl_copia.text()
    d.misura()
    d.aspetta_misura()
    assert "sinistro è più forte di 1,2 dB" in d.lbl_misura.text(), d.lbl_misura.text()
    assert d.chk_bil.isChecked() and d.cb_lato.currentData() == -1
    assert abs(d.bilanciamento() + 1.2) < 1e-9
    assert "bilanciati" in d.lbl_copia.text()
    assert bozze.apri(b.cartella).dati["bilancia"] is True
    d.chk_cd.setChecked(False)
    d.chk_mp3.setChecked(False)
    d.chk_master.setChecked(True)
    d.avvia()
    d.aspetta()
    assert "Fatto" in d.lbl_stato.text(), d.lbl_stato.text()
    out = [n for n in os.listdir(f.imp.cartella_esporta()) if "master" in n][0]
    m = finestra_esporta.esporta.misura_bilanciamento(os.path.join(f.imp.cartella_esporta(), out))
    assert abs(m["differenza_db"]) < 0.05
    with wavlive.Lettore(b.wav) as r:                 # la bozza resta com'era
        assert np.array_equal(r.leggi(0, r.frame), x)
    # riaprendo la finestra le scelte della bozza ci sono ancora
    d.close()
    d2 = finestra_esporta.FinestraEsporta(bozze.apri(b.cartella), f.imp, f)
    assert d2.chk_bil.isChecked() and abs(d2.bilanciamento() + 1.2) < 1e-9
    assert "1,2 dB" in d2.lbl_misura.text()
    d2.close()
    f.close()


def test_bilancia_mono(tmp_path, monkeypatch):
    import bozze
    import finestra_esporta
    import numpy as np
    import wavlive
    app, f = _finestra(tmp_path, monkeypatch)
    b = bozze.nuova(str(tmp_path), "Mono", 48000, "float32", 1)
    w = wavlive.WavLive(b.wav, 48000, 1, "float32")
    w.scrivi(np.zeros((4800, 1), dtype=np.float32))
    w.chiudi()
    d = finestra_esporta.FinestraEsporta(bozze.apri(b.cartella), f.imp, f)
    assert not d.chk_bil.isEnabled() and not d.btn_misura.isEnabled()
    assert d.bilanciamento() == 0.0 and "mono" in d.lbl_misura.text()
    d.close()
    f.close()


def test_mac_scegli_uscita(tmp_path, monkeypatch):
    """Mac, suono del Mac: il menu Scheda elenca le uscite e cambiarla riapre la cattura."""
    sys.path.insert(0, os.path.dirname(__file__))
    import cattura
    from test_cattura import FINTO
    monkeypatch.setattr(cattura, "disponibile", lambda: True)
    monkeypatch.setattr(cattura, "_comando", lambda *a: [sys.executable, FINTO] + list(a))
    monkeypatch.setattr(cattura, "_SENZA_FINESTRA", 0)
    monkeypatch.setattr(cattura, "MAC", True)
    monkeypatch.setattr(cattura, "permesso_nel_pacchetto", lambda: True)
    monkeypatch.setattr(cattura, "ripristina_uscita", lambda: None)
    stato = {"attuale": "mini"}
    monkeypatch.setattr(cattura, "uscite", lambda: {
        "ok": True, "attuale": stato["attuale"],
        "uscite": [{"uid": "mini", "nome": "Altoparlanti Mac mini"},
                   {"uid": "presonus", "nome": "Studio 26"}]})
    scelte = []

    def imposta(uid):
        scelte.append(uid)
        stato["attuale"] = uid
        return True
    monkeypatch.setattr(cattura, "imposta_uscita", imposta)
    freq = {"mini": 44100, "presonus": 48000}
    monkeypatch.setattr(cattura, "frequenze", lambda uid: {
        "ok": True, "attuale": freq[uid], "frequenze": [44100, 48000, 96000]})

    def imposta_f(uid, hz):
        freq[uid] = hz
        scelte.append((uid, hz))
        return hz
    monkeypatch.setattr(cattura, "imposta_frequenza", imposta_f)
    # qui la cattura finta arriva alla frequenza dell'uscita
    monkeypatch.setattr(cattura.StreamCattura, "samplerate", property(lambda st: st._richiesta))
    monkeypatch.setattr(cattura, "info", lambda tempo=8: {
        "ok": True, "rate": freq[stato["attuale"]], "dispositivo": stato["attuale"]})
    app, f = _finestra(tmp_path, monkeypatch)
    f.cb_sorgente.setCurrentIndex(f.cb_sorgente.findData("sistema"))
    assert f.btn_rec.isEnabled(), f.lbl_ingresso.text()
    assert [f.cb_scheda.itemText(i) for i in range(f.cb_scheda.count())] == [
        "Altoparlanti Mac mini", "Studio 26"]
    voce = f.cb_sorgente.findText("Suono del Mac con AudioLab Cavo: installalo da Informazioni → "
                                  "Impostazioni")
    assert voce > 0 and not f.cb_sorgente.model().item(voce).isEnabled()
    assert f.cb_scheda.isEnabled() and f.cb_scheda.currentText() == "Altoparlanti Mac mini"
    assert not f.cb_driver.isEnabled()
    assert f.cb_frequenza.isEnabled() and f.cb_frequenza.count() == 3
    assert f.cb_frequenza.currentData() == 44100
    f.cb_scheda.setCurrentIndex(1)
    assert scelte == ["presonus"]
    assert f.cb_scheda.currentText() == "Studio 26" and f.btn_rec.isEnabled()
    assert f.cb_frequenza.currentData() == 48000
    f.cb_frequenza.setCurrentIndex(f.cb_frequenza.findData(96000))
    assert scelte[-1] == ("presonus", 96000)
    assert f.cb_frequenza.currentData() == 96000 and f.btn_rec.isEnabled()
    assert "96" in f.lbl_ingresso.text()
    f.close()


def test_mac_motivi(tmp_path, monkeypatch):
    """Mac: ogni motivo per cui «Suono del Mac» non va è scritto nel menu."""
    import cattura
    import main
    monkeypatch.setattr(cattura, "MAC", True)
    casi = [
        (dict(disp=False, prob="manca"), {}, "scarica di nuovo il .dmg"),
        (dict(disp=False, prob="bloccato", trasl=True), {}, "sposta la cartella VinylRecord in Applicazioni"),
        (dict(disp=False, prob="bloccato"), {}, "xattr -dr com.apple.quarantine"),
        (dict(permesso=False), {"ok": True}, "scarica una volta il .dmg"),
        (dict(), {"ok": False, "supportato": False}, "serve macOS 14.2"),
        (dict(), {"ok": False, "errore": "boh"}, "non risponde (boh)"),
        (dict(), {"ok": True, "per_app": True, "app": []}, None),
    ]
    for stato, ses, atteso in casi:
        monkeypatch.setattr(cattura, "disponibile", lambda s=stato: s.get("disp", True))
        monkeypatch.setattr(cattura, "problema", lambda s=stato: s.get("prob"))
        monkeypatch.setattr(cattura, "traslocata", lambda s=stato: s.get("trasl", False))
        monkeypatch.setattr(cattura, "permesso_nel_pacchetto", lambda s=stato: s.get("permesso", True))
        motivo = main.Finestra._motivo_mac(ses)
        assert (motivo is None) if atteso is None else (atteso in motivo), (stato, motivo)


def test_mac_avviso_microfono(tmp_path, monkeypatch):
    import cattura
    app, f = _finestra(tmp_path, monkeypatch)
    monkeypatch.setattr(cattura, "MAC", True)
    monkeypatch.setattr(cattura, "disponibile", lambda: True)
    monkeypatch.setattr(cattura, "microfono", lambda: "concesso")
    f._mostra_ingresso("Ingresso aperto: prova", True)
    f._avviso_microfono()
    assert "Microfono" not in f.lbl_ingresso.text()
    monkeypatch.setattr(cattura, "microfono", lambda: "negato")
    f._avviso_microfono()
    assert "Privacy e sicurezza → Microfono" in f.lbl_ingresso.text()
    assert f.lbl_ingresso.objectName() == "errore"
    f.close()


def test_salvataggio_automatico(tmp_path, monkeypatch):
    """Stop → il file nel formato scelto in Impostazioni compare da solo in Esportati;
    con «tieni solo il file salvato» la bozza va nel cestino."""
    sys.path.insert(0, os.path.dirname(__file__))
    from test_registratore import SchedaFinta, _segnale
    import registratore
    import bozze
    import esporta
    from PySide6.QtCore import QFile
    monkeypatch.setattr(dispositivi, "elenco_schede", lambda i: [
        {"indice": 3, "nome": "Quantum finta", "ingressi": 2, "frequenza": 48000}])
    monkeypatch.setattr(dispositivi, "frequenze_possibili", lambda *a: [48000])
    reg = registratore.Registratore(lambda **p: SchedaFinta(_segnale(48000 * 30), **p))
    monkeypatch.setattr(registratore, "Registratore", lambda: reg)
    cestino = []
    monkeypatch.setattr(QFile, "moveToTrash", staticmethod(lambda p: cestino.append(p) or True))
    app, f = _finestra(tmp_path, monkeypatch, [(0, "Prova", "Prova")])
    import time
    for scelta, solo, estensione in (("mp3", False, ".mp3"), ("flac", True, ".flac"),
                                     ("cd", False, ".wav")):
        f.imp.set("salva_auto", scelta)
        f.imp.set("salva_auto_solo", solo)
        f.ed_nome.setText("Auto %s" % scelta)
        f.btn_rec.click()
        fine = time.time() + 10
        while reg.stato_registrazione()[0] < 0.5 and time.time() < fine:
            time.sleep(0.05)
            app.processEvents()
        f.btn_rec.click()
        f.aspetta_salvataggio()
        usciti = [n for n in os.listdir(f.imp.cartella_esporta()) if n.startswith("Auto %s" % scelta)]
        assert len(usciti) == 1 and usciti[0].endswith(estensione), usciti
        assert "Salvata anche in %s" % esporta.SALVA_AUTO[scelta] in f.lbl_info.text(), f.lbl_info.text()
        assert ("cestino" in f.lbl_info.text()) == solo
    assert len(cestino) == 1 and "Auto flac" in cestino[0]
    # «niente»: nessun file in più
    prima = len(os.listdir(f.imp.cartella_esporta()))
    f.imp.set("salva_auto", "")
    f.btn_rec.click()
    time.sleep(0.6)
    app.processEvents()
    f.btn_rec.click()
    f.aspetta_salvataggio()
    assert len(os.listdir(f.imp.cartella_esporta())) == prima
    assert len(bozze.elenco(str(tmp_path))) == 4
    f.close()


def test_impostazione_salvataggio(tmp_path, monkeypatch):
    import finestra_info
    app, f = _finestra(tmp_path, monkeypatch)
    d = finestra_info.FinestraInfo(f, "0", "3", f.imp, None, 1)
    assert d.cb_salva.currentData() == "" and not d.chk_salva_solo.isEnabled()
    d.cb_salva.setCurrentIndex(d.cb_salva.findData("mp3"))
    assert f.imp.get("salva_auto") == "mp3" and d.chk_salva_solo.isEnabled()
    d.chk_salva_solo.setChecked(True)
    assert f.imp.get("salva_auto_solo") is True
    d.close()
    f.close()


def test_frequenza_vera_della_cattura(tmp_path, monkeypatch):
    """Uscita a 44,1 kHz ma la cattura arriva a 48 kHz (come la singola app su Windows o il Mac
    dopo un cambio di frequenza): il file va scritto a 48 kHz, altrimenti suona più lento."""
    sys.path.insert(0, os.path.dirname(__file__))
    import cattura
    import bozze
    import time
    import wavlive
    from test_cattura import FINTO
    monkeypatch.setattr(cattura, "disponibile", lambda: True)
    monkeypatch.setattr(cattura, "_comando", lambda *a: [sys.executable, FINTO] + list(a))
    monkeypatch.setattr(cattura, "_SENZA_FINESTRA", 0)
    monkeypatch.setattr(cattura, "info", lambda tempo=8: {
        "ok": True, "rate": 44100, "dispositivo": "Altoparlanti a 44,1"})
    app, f = _finestra(tmp_path, monkeypatch)
    f.cb_sorgente.setCurrentIndex(f.cb_sorgente.findData("sistema"))
    assert f.btn_rec.isEnabled(), f.lbl_ingresso.text()
    assert f.reg.config["frequenza"] == 48000 and f.reg.config["richiesta"] == 44100
    assert f.cb_frequenza.currentData() == 48000
    assert "48 kHz" in f.lbl_ingresso.text()
    f.btn_rec.click()
    fine = time.time() + 10
    while f.reg.stato_registrazione()[0] < 0.2 and time.time() < fine:
        time.sleep(0.05)
    f.btn_rec.click()
    b = bozze.elenco(str(tmp_path))[0]
    assert b.dati["frequenza"] == 48000
    assert wavlive.leggi_info(b.wav)["rate"] == 48000
    f.close()


def test_windows_sceglie_uscita(tmp_path, monkeypatch):
    """Windows, suono del computer: il menu Scheda elenca le uscite (anche Cavo 1 e Cavo 2)
    e si registra quella scelta, senza cambiare la predefinita; con un'app la Scheda è
    «qualsiasi uscita»."""
    sys.path.insert(0, os.path.dirname(__file__))
    import cattura
    from test_cattura import FINTO
    monkeypatch.setattr(cattura, "MAC", False)
    monkeypatch.setattr(cattura, "disponibile", lambda: True)
    monkeypatch.setattr(cattura, "_comando", lambda *a: [sys.executable, FINTO] + list(a))
    monkeypatch.setattr(cattura, "_SENZA_FINESTRA", 0)
    monkeypatch.setattr(cattura, "uscite", lambda: {
        "ok": True, "attuale": "{presonus}",
        "uscite": [{"uid": "{presonus}", "nome": "Altoparlanti (PreSonus Studio 26)"},
                   {"uid": "{cavo1}", "nome": "Cavo 1 (AudioLoopBack)"},
                   {"uid": "{cavo2}", "nome": "Cavo 2 (AudioLoopBack)"}]})
    chieste = []

    def info(tempo=8, uscita=None):
        chieste.append(uscita)
        nomi = {None: "PreSonus", "{cavo1}": "Cavo 1 (AudioLoopBack)"}
        return {"ok": True, "rate": 48000, "dispositivo": nomi.get(uscita, uscita)}
    monkeypatch.setattr(cattura, "info", info)
    app, f = _finestra(tmp_path, monkeypatch)
    f.cb_sorgente.setCurrentIndex(f.cb_sorgente.findData("sistema"))
    assert f.cb_scheda.count() == 3 and f.cb_scheda.isEnabled()
    assert f.cb_scheda.currentText().startswith("Altoparlanti")
    assert f.reg.stream.comando == ("sistema",)
    f.cb_scheda.setCurrentIndex(1)
    assert f.imp.get("uscita_windows") == "{cavo1}"
    assert f.reg.stream.comando == ("sistema", "{cavo1}") and chieste[-1] == "{cavo1}"
    assert f.cb_scheda.currentText() == "Cavo 1 (AudioLoopBack)" and f.btn_rec.isEnabled()
    assert not f.cb_frequenza.isEnabled()          # la frequenza la decide Windows
    # riaprendo il programma la scelta resta
    f.close()
    app, f2 = _finestra(tmp_path, monkeypatch)
    f2.imp.set("uscita_windows", "{cavo1}")
    f2.cb_sorgente.setCurrentIndex(0)
    f2.cb_sorgente.setCurrentIndex(f2.cb_sorgente.findData("sistema"))
    assert f2.cb_scheda.currentText() == "Cavo 1 (AudioLoopBack)"
    # con un'app: la Scheda sceglie su quale uscita suona l'app
    spostamenti = []
    monkeypatch.setattr(cattura, "instradamento", lambda pid: "")
    monkeypatch.setattr(cattura, "instrada",
                        lambda pid, uid="": spostamenti.append((pid, uid)) or (True, ""))
    k = next(i for i in range(f2.cb_sorgente.count()) if str(f2.cb_sorgente.itemData(i)).startswith("app:"))
    f2.cb_sorgente.setCurrentIndex(k)
    assert f2.cb_scheda.currentText() == "Uscita predefinita di Windows" and f2.cb_scheda.isEnabled()
    assert f2.cb_scheda.count() == 4 and f2.btn_rec.isEnabled()
    comando = f2.reg.stream.comando
    f2.cb_scheda.setCurrentIndex(f2.cb_scheda.findText("Cavo 1 (AudioLoopBack)"))
    assert spostamenti and spostamenti[-1][1] == "{cavo1}"
    assert f2.reg.stream.comando == comando          # la cattura dell'app non si ferma
    assert "ora suona su: Cavo 1" in f2.lbl_info.text()
    f2.cb_scheda.setCurrentIndex(0)
    assert spostamenti[-1][1] == ""                 # di nuovo sulla predefinita
    # se Windows non lo permette lo si dice, e la registrazione va comunque
    monkeypatch.setattr(cattura, "instrada", lambda pid, uid="": (False, "non supportato"))
    f2.cb_scheda.setCurrentIndex(2)
    assert "Mixer volume" in f2.lbl_info.text() and f2.btn_rec.isEnabled()
    f2.close()


def test_driver_libero_con_il_suono_del_computer(tmp_path, monkeypatch):
    """Con «Suono del computer» o un'app il Driver resta sceglibile: un driver della scheda
    riporta da solo alla sorgente «Scheda audio» con quel driver."""
    sys.path.insert(0, os.path.dirname(__file__))
    import cattura
    from test_cattura import FINTO
    monkeypatch.setattr(cattura, "disponibile", lambda: True)
    monkeypatch.setattr(cattura, "_comando", lambda *a: [sys.executable, FINTO] + list(a))
    monkeypatch.setattr(cattura, "_SENZA_FINESTRA", 0)
    app, f = _finestra(tmp_path, monkeypatch, [(0, "Windows WASAPI", "WASAPI"), (1, "ASIO", "ASIO")])
    f.cb_sorgente.setCurrentIndex(f.cb_sorgente.findData("sistema"))
    testi = [f.cb_driver.itemText(i) for i in range(f.cb_driver.count())]
    assert testi[0] == "Suono del computer" and "ASIO (scheda audio)" in testi
    assert f.cb_driver.isEnabled()
    f.cb_driver.setCurrentIndex(f.cb_driver.findText("ASIO (scheda audio)"))
    assert f.sorgente() == "scheda"
    assert f.cb_driver.currentData() == (1, "ASIO") and f.cb_driver.isEnabled()
    f.close()
