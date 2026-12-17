# AudioLab - VinylRecord 0.2.3

Registrazione dei dischi in vinile, stabile e senza "progetti" da salvare: l'audio viene scritto sul disco mentre registri. Fa parte di AudioLab insieme ad AudioOptimizer, che si occupa del restauro e del suono.

## Scarica

| Sistema | File |
|---|---|
| Windows 10/11 (64 bit) | **VinylRecord_Windows.zip** |
| Mac Intel (macOS 10.15 Catalina o più recente) | **VinylRecord_Mac_Intel.zip** |
| Mac con chip M1, M2, M3, M4… (macOS 12.3 o più recente) | **VinylRecord_Mac_AppleSilicon.zip** |
| Aggiornamento (chi ha già la base 2, Windows e Mac) | **VinylRecord_App.zip** |
| Guida all'uso (PDF, 10 pagine, con le immagini) | **Guida_VinylRecord.pdf** |

Per sapere che Mac hai: menu Apple → Informazioni su questo Mac. "Chip Apple M…" = Apple Silicon, "Processore Intel…" = Intel.

**Windows:** estrai lo zip dove vuoi (per esempio in Documenti) e avvia `VinylRecord.exe`.

**Mac:** estrai lo zip, sposta la cartella VinylRecord col Finder dove vuoi tenerla (per esempio in Applicazioni), poi la prima volta tasto destro su VinylRecord.app → Apri → Apri (l'app non è firmata da Apple). Quando macOS chiede di usare il **microfono** rispondi OK: è il permesso per gli ingressi della scheda audio, senza il quale la registrazione esce muta. Se macOS dice che l'app "è danneggiata", apri il Terminale e scrivi `xattr -dr com.apple.quarantine ` seguito dalla cartella VinylRecord trascinata nella finestra, poi Invio.

## Cosa fa

- **Driver:** ASIO (consigliato) e WASAPI esclusivo su Windows, Core Audio su Mac; scelta della scheda, della coppia di ingressi e della frequenza (44,1 – 192 kHz), con le sole frequenze che la scheda accetta.
- **Stabile:** se il driver non si apre il programma non si blocca e spiega il motivo in italiano (scheda occupata da un altro programma, frequenza non accettata, scheda scollegata…), con il pulsante Riprova. Se la scheda si scollega mentre registri, quanto registrato resta salvato.
- **Livelli:** indicatori con tenuta del picco, picco massimo e spie CLIP.
- **Registrazione** in WAV 24 bit o 32 bit float, scritta sul disco mentre si registra: anche se il programma o il computer si spengono di colpo, l'audio resta e viene riparato al successivo avvio.
- **Pausa / Riprendi** nello stesso file, con una dissolvenza di 10 ms ai punti di pausa contro i clic; **Scarta** sposta la registrazione nel cestino.
- **Bozze automatiche:** niente "salva progetto"; ogni registrazione si ritrova nell'elenco delle bozze.
- **Esporta:** master in 24 bit o 32 bit float alla frequenza della registrazione (copia identica al bit se il formato è lo stesso) e **copia CD 16 bit / 44,1 kHz** con ricampionamento di alta qualità (piatto fino a circa 20 kHz, oltre 100 dB di attenuazione sopra 22,05 kHz) e dither TPDF.

Le registrazioni vanno in `Documenti/AudioLab VinylRecord` (si può cambiare dal programma).

## Novità della 0.2.3

- Pulsante **Aggiorna** in alto a destra: controlla su GitHub se c'è una versione nuova e la installa con un clic (solo la cartella app, meno di 1 MB), poi riavvia il programma. Facoltativo il controllo silenzioso all'avvio. Da questa versione in poi non serve più scaricare gli aggiornamenti a mano.
- Pulsante **Informazioni** in alto a destra: versione e base, **Apri la guida (PDF)**, pagina su GitHub, crediti e licenza.
- Scheda **Impostazioni**: tema automatico, chiaro o scuro (utile sui Mac con macOS 10.15, dove l'automatico resta chiaro) il controllo degli aggiornamenti all'avvio e le cartelle di bozze ed esportazioni.
- Guida aggiornata.

## Novità della 0.2.2

- **Guida all'uso in PDF**, anche dentro i pacchetti.
- Finita un'esportazione, **Chiudi** diventa il pulsante principale; "Esporta di nuovo" si accende solo se cambi qualcosa.

Licenza GPL-3.0.
