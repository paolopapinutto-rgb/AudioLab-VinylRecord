# AudioLab - VinylRecord

Registrazione dei dischi in vinile, stabile e senza "progetti" da salvare.

Fa parte di AudioLab insieme ad [AudioOptimizer](https://github.com/paolopapinutto-rgb/AudioLab-AudioOptimizer), che si occupa del restauro e del suono.

## Passo 1 (versione 0.1)

- **Driver ASIO** (consigliato) e **WASAPI esclusivo**, oltre a DirectSound e MME per compatibilità
- Scelta della scheda, della coppia di ingressi (1-2, 3-4…) e della frequenza (44,1 – 192 kHz): il programma propone solo le frequenze che la scheda accetta
- Se l'ingresso non si apre il programma non si blocca: spiega il motivo in italiano (scheda occupata da un altro programma, frequenza non accettata, scheda scollegata…) e si riprova con un clic
- **Indicatori di livello** con tenuta del picco, picco massimo e spie **CLIP**
- Registrazione in **WAV 24 bit** o **32 bit float**, scritta sul disco mentre si registra: anche se il programma o il computer si spengono di colpo, l'audio registrato fin lì resta
- La scrittura su disco è separata dall'audio (coda e thread a parte) e le eventuali interruzioni del driver vengono contate e mostrate
- **Bozze automatiche**: ogni registrazione è una cartella con il WAV e un file `bozza.json`; niente "salva progetto". Le registrazioni rimaste a metà vengono riparate al successivo avvio

Cartella predefinita: `Documenti\AudioLab VinylRecord\Bozze`

## Passo 2 (versione 0.2)

- **Esporta** da una bozza:
  - **master** in WAV 24 bit o 32 bit float alla frequenza della registrazione (se il formato è lo stesso, copia identica al bit)
  - **copia CD** 16 bit / 44,1 kHz: ricampionamento polifase con filtro di Kaiser (piatto fino a circa 20 kHz, oltre 100 dB di attenuazione sopra 22,05 kHz) e dither TPDF
- Lavoro a blocchi in un thread a parte, con barra di avanzamento e Annulla; un'esportazione annullata non lascia file a metà
- Avviso se nel passaggio a 24 o 16 bit qualche campione sopra 0 dBFS viene tagliato (solo da registrazioni a 32 bit float)
- I file vanno in `Documenti\AudioLab VinylRecord\Esportati` (si può cambiare)

## Prossimi passi

3. Divisione dei brani con la forma d'onda
4. Tag e copertina da Discogs
5. De-click (lo stesso di AudioOptimizer), facoltativo
6. Pulsante per aprire la bozza in AudioOptimizer

## Piattaforme

- Windows (exe) e macOS (app; Intel da macOS 10.15 Catalina a ogni modifica, Apple Silicon su richiesta), compilati automaticamente con GitHub Actions
- Su Mac il driver è Core Audio (ASIO e WASAPI esistono solo su Windows); al primo avvio macOS chiede il permesso di usare gli ingressi audio
- Suono del computer e singole app: su Windows con `vr_cattura.exe` (WASAPI, `cattura/windows`), sul Mac con `vr_cattura_mac` (process tap di Core Audio, macOS 14.2+, `cattura/mac`) oppure, sui Mac più vecchi, con il cavo virtuale **AudioLab Cavo** (`cattura/mac/cavo`, dal codice di [BlackHole](https://github.com/ExistentialAudio/BlackHole), GPL-3.0)

## Tecnologie

- Python 3, PySide6 (interfaccia), numpy, scipy (ricampionamento), soundfile / libsndfile (FLAC, AIFF, MP3)
- sounddevice / PortAudio, nella versione con ASIO inclusa nel pacchetto per Windows

## Base e app

Come AudioOptimizer, il programma compilato è diviso in due parti:

- **base** (`base/avvio.py`, numero in `BASE_VERSIONE`): l'exe con Python, Qt, librerie e una copia interna del programma. Si scarica una volta sola.
- **app** (`src/`, versione in `VERSIONE`): il codice del programma, nella cartella `app` accanto all'exe. Gli aggiornamenti normali sono solo questa cartella (`VinylRecord_App.zip`).

## Avvio dal codice sorgente

```
pip install -r requirements.txt
python src/main.py
```

## Guida

Guida all'uso in PDF: `src/Guida_VinylRecord.pdf` (inclusa nei pacchetti e nella release). Si rigenera con:

```
QT_QPA_PLATFORM=offscreen python strumenti/guida/immagini.py /tmp/guida_img
python strumenti/guida/crea_guida.py /tmp/guida_img src/Guida_VinylRecord.pdf
```

## Licenza

GPL-3.0
