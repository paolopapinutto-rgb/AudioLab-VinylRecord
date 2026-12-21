# AudioLab Cavo

Cavo audio virtuale per il Mac usato da AudioLab - VinylRecord (sorgente
«Suono del Mac» sui Mac dove non c'è la cattura nativa, cioè prima di macOS
14.2). Quello che esce verso «AudioLab Cavo» si ritrova all'ingresso di
«AudioLab Cavo»: VinylRecord lo mette insieme all'uscita normale, così si sente
e intanto si registra.

È costruito dal codice di **BlackHole** di Existential Audio Inc.
(https://github.com/ExistentialAudio/BlackHole), licenza GPL-3.0 (testo in
`LICENSE_BlackHole.txt`). Non è BlackHole né una sua versione ufficiale: il nome,
l'icona, gli identificativi (bundle `it.audiolab.cavo`, UID del dispositivo) sono
diversi, come chiede la licenza per le versioni modificate. Il codice in `cavo.c`
è quello originale con in testa questa nota; nome, canali e frequenze si passano
come costanti al momento della compilazione (vedi `.github/workflows/build.yml`).

Si installa in `/Library/Audio/Plug-Ins/HAL/AudioLabCavo.driver` (serve la
password di amministratore) e si toglie cancellando quella cartella.
