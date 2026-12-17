"""Disegna l'icona di VinylRecord (disco nero con solchi, etichetta azzurra e
punto rosso di registrazione, su riquadro chiaro come AudioOptimizer).

Uso: python disegna_icona.py   (richiede cairocffi e Pillow)
Crea icona_<misura>.png, icona.ico (Windows), icona.icns (Mac) e copia nella cartella src
le misure usate come icona della finestra.
"""

import math
import os
import shutil

import cairocffi as cairo
from PIL import Image

QUI = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(QUI, "..", "..", "src")
MISURE = (16, 24, 32, 48, 64, 128, 256, 512, 1024)
AZZURRO = (0.10, 0.55, 1.0)
ROSSO = (0.90, 0.28, 0.30)


def disegna(S):
    sup = cairo.ImageSurface(cairo.FORMAT_ARGB32, S, S)
    ctx = cairo.Context(sup)
    # riquadro chiaro arrotondato
    r = S * 0.2
    ctx.new_path()
    ctx.arc(S - r, r, r, -math.pi / 2, 0)
    ctx.arc(S - r, S - r, r, 0, math.pi / 2)
    ctx.arc(r, S - r, r, math.pi / 2, math.pi)
    ctx.arc(r, r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()
    g = cairo.LinearGradient(0, 0, 0, S)
    g.add_color_stop_rgb(0, 0.97, 0.97, 0.98)
    g.add_color_stop_rgb(1, 0.88, 0.89, 0.91)
    ctx.set_source(g)
    ctx.fill()
    c = S / 2
    R = S * 0.42
    # disco
    ctx.arc(c, c, R, 0, 2 * math.pi)
    ctx.set_source_rgb(0.07, 0.07, 0.08)
    ctx.fill()
    # solchi (solo dove la misura lo permette)
    if S >= 48:
        ctx.set_line_width(max(1.0, S / 256))
        for k in range(5):
            rr = R * (0.55 + 0.085 * k)
            ctx.arc(c, c, rr, 0, 2 * math.pi)
            ctx.set_source_rgba(1, 1, 1, 0.10)
            ctx.stroke()
    # riflesso
    ctx.save()
    ctx.arc(c, c, R * 0.96, -2.4, -1.6)
    ctx.arc_negative(c, c, R * 0.45, -1.6, -2.4)
    ctx.close_path()
    ctx.set_source_rgba(1, 1, 1, 0.13)
    ctx.fill()
    ctx.restore()
    # etichetta azzurra e foro
    ctx.arc(c, c, R * 0.36, 0, 2 * math.pi)
    ctx.set_source_rgb(*AZZURRO)
    ctx.fill()
    ctx.arc(c, c, max(1.0, R * 0.05), 0, 2 * math.pi)
    ctx.set_source_rgb(0.07, 0.07, 0.08)
    ctx.fill()
    # punto rosso di registrazione in basso a destra
    rp = S * 0.13
    xp, yp = S * 0.80, S * 0.80
    ctx.arc(xp, yp, rp * 1.25, 0, 2 * math.pi)
    ctx.set_source_rgb(0.97, 0.97, 0.98)
    ctx.fill()
    ctx.arc(xp, yp, rp, 0, 2 * math.pi)
    ctx.set_source_rgb(*ROSSO)
    ctx.fill()
    return sup


def main():
    for s in MISURE:
        disegna(s).write_to_png(os.path.join(QUI, "icona_%d.png" % s))
    grande = Image.open(os.path.join(QUI, "icona_256.png"))
    grande.save(os.path.join(QUI, "icona.ico"),
                sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    Image.open(os.path.join(QUI, "icona_1024.png")).save(os.path.join(QUI, "icona.icns"))
    for s in (16, 32, 48, 256):
        shutil.copy(os.path.join(QUI, "icona_%d.png" % s), os.path.join(SRC, "icona_%d.png" % s))


if __name__ == "__main__":
    main()
