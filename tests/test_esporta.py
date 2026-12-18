"""Prove dell'esportazione: copia identica, ricampionamento a blocchi uguale a
quello sul file intero, qualità del filtro, dither, annullamento."""

import os
import sys

import numpy as np
from scipy import signal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import bozze  # noqa: E402
import esporta  # noqa: E402
import wavlive  # noqa: E402


def _wav(p, x, sr, formato="float32"):
    w = wavlive.WavLive(str(p), sr, x.shape[1], formato)
    w.scrivi(x)
    w.chiudi()
    return str(p)


def _toni(sr, secondi, freq=(1000.0, 30000.0), ampiezza=0.5):
    t = np.arange(int(sr * secondi)) / sr
    return np.stack([ampiezza * np.sin(2 * np.pi * f * t) for f in freq], axis=1).astype(np.float32)


def test_master_stesso_formato_copia_identica(tmp_path):
    src = _wav(tmp_path / "r.wav", _toni(96000, 0.5), 96000, "pcm24")
    out = str(tmp_path / "m.wav")
    r = esporta.esporta(src, out, "pcm24")
    assert r["copia"]
    with open(src, "rb") as a, open(out, "rb") as b:
        assert a.read() == b.read()


def test_master_float_in_24bit(tmp_path):
    x = _toni(48000, 0.5)
    x[100, 0] = 1.3        # sopra 0 dBFS: in 24 bit si taglia
    src = _wav(tmp_path / "r.wav", x, 48000)
    out = str(tmp_path / "m.wav")
    r = esporta.esporta(src, out, "pcm24")
    assert not r["copia"] and r["tagliati"] == 1
    y, sr = wavlive.leggi(out)
    assert sr == 48000 and len(y) == len(x)
    assert wavlive.leggi_info(out)["formato"] == "pcm24"


def test_a_blocchi_come_sul_file_intero(tmp_path, monkeypatch):
    monkeypatch.setattr(esporta, "BLOCCO", 5000)
    rng = np.random.default_rng(3)
    x = (0.3 * rng.standard_normal((96000 * 2 + 1234, 2))).astype(np.float32)
    src = _wav(tmp_path / "r.wav", x, 96000)
    out = str(tmp_path / "cd.wav")
    esporta.esporta(src, out, "float32", 44100)
    y, sr = wavlive.leggi(out)
    p, q = esporta.rapporto(96000, 44100)
    atteso = signal.resample_poly(x.astype(np.float64), p, q, axis=0,
                                  window=esporta.filtro(96000, 44100))
    assert sr == 44100 and len(y) == len(atteso)
    assert np.max(np.abs(y - atteso)) < 1e-6


def test_qualita_ricampionamento(tmp_path):
    for sr in (48000, 96000, 192000):
        src = _wav(tmp_path / ("r%d.wav" % sr), _toni(sr, 2.0, (1000.0, 23000.0)), sr)
        out = str(tmp_path / ("cd%d.wav" % sr))
        esporta.esporta(src, out, "float32", 44100)
        y, _ = wavlive.leggi(out)
        mezzo = y[22050:-22050]
        ampiezza = np.sqrt(2) * mezzo[:, 0].std()
        assert abs(20 * np.log10(ampiezza / 0.5)) < 0.01           # 1 kHz intatto
        assert 20 * np.log10(np.abs(mezzo[:, 1]).max() / 0.5) < -95  # 23 kHz (sopra i 22,05 kHz) sparito


def test_copia_cd_con_dither(tmp_path):
    silenzio = np.zeros((96000, 2), dtype=np.float32)
    src = _wav(tmp_path / "r.wav", silenzio, 96000, "pcm24")
    out = str(tmp_path / "cd.wav")
    esporta.esporta(src, out, "pcm16", 44100, dither=True, seme=7)
    info = wavlive.leggi_info(out)
    assert info["formato"] == "pcm16" and info["rate"] == 44100
    y, _ = wavlive.leggi(out)
    valori = np.unique(np.rint(y * 32768))
    assert set(valori) <= {-1.0, 0.0, 1.0} and len(valori) == 3   # rumore di 1 LSB


def test_annullamento_non_lascia_file(tmp_path, monkeypatch):
    monkeypatch.setattr(esporta, "BLOCCO", 3200)
    src = _wav(tmp_path / "r.wav", _toni(96000, 1.0), 96000)
    out = str(tmp_path / "cd.wav")
    try:
        esporta.esporta(src, out, "pcm16", 44100, True, annullato=lambda: True)
        assert False, "doveva annullare"
    except esporta.Annullato:
        pass
    assert os.listdir(tmp_path) == ["r.wav"]


def test_nomi(tmp_path):
    b = bozze.nuova(str(tmp_path), "Artista - Album lato A", 96000, "pcm24", 2)
    lav = esporta.lavori(b, str(tmp_path / "out"), "float32", True)
    nomi = [os.path.basename(x["percorso"]) for x in lav]
    assert nomi == ["Artista - Album lato A - master 32bit float 96 kHz.wav",
                    "Artista - Album lato A - CD 16bit 44,1 kHz.wav"]
    (tmp_path / "x.wav").write_bytes(b"")
    assert esporta.nome_libero(str(tmp_path / "x.wav")).endswith("x (2).wav")


def test_flac_aiff_mp3(tmp_path):
    import soundfile as sf
    x = _toni(96000, 1.0, (1000.0, 23000.0))
    src = _wav(tmp_path / "r.wav", x, 96000)
    casi = [("flac", "pcm24", None, "FLAC", "PCM_24", 96000),
            ("aiff", "float32", None, "AIFF", "FLOAT", 96000),
            ("flac", "pcm16", 44100, "FLAC", "PCM_16", 44100),
            ("mp3", "mp3", 44100, "MP3", "MPEG_LAYER_III", 44100)]
    for cont, fmt, sr, formato, sottotipo, sr_atteso in casi:
        out = str(tmp_path / ("o_%s_%s.%s" % (cont, fmt, cont)))
        esporta.esporta(src, out, fmt, sr, dither=(fmt == "pcm16"), contenitore=cont,
                        titolo="Lato A")
        i = sf.info(out)
        assert (i.format, i.subtype, i.samplerate) == (formato, sottotipo, sr_atteso)
        assert abs(i.duration - 1.0) < 0.06
        y, s2 = sf.read(out)
        mezzo = y[s2 // 4:-s2 // 4]
        assert abs(np.sqrt(2) * mezzo[:, 0].std() - 0.5) < 0.01
        if cont != "aiff":
            assert sf.SoundFile(out).title == "Lato A"
    # nessun file provvisorio rimasto
    assert not [n for n in os.listdir(tmp_path) if ".parziale" in n]


def test_mp3_320_costante(tmp_path):
    rng = np.random.default_rng(1)
    x = (0.3 * rng.standard_normal((44100 * 10, 2))).astype(np.float32)
    src = _wav(tmp_path / "r.wav", x, 44100)
    out = str(tmp_path / "o.mp3")
    esporta.esporta(src, out, "mp3", 44100, contenitore="mp3")
    kbps = os.path.getsize(out) * 8 / 10 / 1000
    assert 310 < kbps < 330


def test_flac_senza_float():
    assert esporta.formato_ammesso("flac", "float32") == "pcm24"
    assert esporta.formato_ammesso("aiff", "float32") == "float32"


def test_nomi_con_formati(tmp_path):
    b = bozze.nuova(str(tmp_path), "Lato B", 48000, "float32", 2)
    lav = esporta.lavori(b, str(tmp_path), "float32", True, "flac", "aiff", True)
    assert [os.path.basename(x["percorso"]) for x in lav] == [
        "Lato B - master 24bit 48 kHz.flac", "Lato B - CD 16bit 44,1 kHz.aiff",
        "Lato B - MP3 320 kbps.mp3"]
    assert lav[0]["formato"] == "pcm24" and lav[2]["contenitore"] == "mp3"


def test_misura_bilanciamento(tmp_path):
    sr = 48000
    t = np.arange(sr * 3) / sr
    x = np.stack([0.3 * np.sin(2 * np.pi * 440 * t), 0.3 * np.sin(2 * np.pi * 440 * t)], 1)
    x[:, 1] *= 10 ** (1.5 / 20)                   # destro più forte di 1,5 dB
    x[int(sr * 0.8):int(sr * 1.6)] = 0.0          # una pausa: non deve contare
    p = str(tmp_path / "s.wav")
    _wav(p, x, sr)
    m = esporta.misura_bilanciamento(p)
    assert abs(m["differenza_db"] - 1.5) < 0.02
    assert abs(m["sinistro_db"] - 20 * np.log10(0.3 / np.sqrt(2))) < 0.05


def test_misura_bilanciamento_silenzio_e_mono(tmp_path):
    p = str(tmp_path / "zero.wav")
    _wav(p, np.zeros((48000, 2)), 48000)
    assert esporta.misura_bilanciamento(p) is None
    p = str(tmp_path / "mono.wav")
    _wav(p, np.full((48000, 1), 0.1), 48000)
    assert esporta.misura_bilanciamento(p) is None


def test_esporta_bilanciato(tmp_path):
    sr = 48000
    x = np.full((sr, 2), 0.5)
    sorgente = str(tmp_path / "s.wav")
    _wav(sorgente, x, sr, "float32")
    out = str(tmp_path / "b.wav")
    r = esporta.esporta(sorgente, out, "float32", bilanciamento=6.0)
    assert not r["copia"]                          # non più una copia identica
    with wavlive.Lettore(out) as l:
        y = l.leggi(0, l.frame)
    assert np.allclose(y[:, 0], 0.5)
    assert np.allclose(y[:, 1], 0.5 * 10 ** (-6 / 20), atol=1e-6)
    out2 = str(tmp_path / "c.wav")
    esporta.esporta(sorgente, out2, "float32", bilanciamento=-3.0)
    with wavlive.Lettore(out2) as l:
        y = l.leggi(0, l.frame)
    assert np.allclose(y[:, 0], 0.5 * 10 ** (-3 / 20), atol=1e-6)
    assert np.allclose(y[:, 1], 0.5)
    assert esporta.testo_bilanciamento(0.0) == "nessuna correzione"
    assert esporta.testo_bilanciamento(-1.24) == "abbassa il sinistro di 1.2 dB"
