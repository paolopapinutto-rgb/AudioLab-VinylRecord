# AudioLab - VinylRecord 0.5.0

Registrazione dei dischi in vinile e del suono del computer o di una singola app (Windows e Mac), stabile e senza "progetti" da salvare: l'audio viene scritto sul disco mentre registri. Fa parte di AudioLab insieme ad AudioOptimizer, che si occupa del restauro e del suono.

## Scarica

| Sistema | File |
|---|---|
| Windows 10/11 (64 bit) | **VinylRecord_Setup.exe** (installatore) oppure VinylRecord_Windows.zip |
| Mac Intel (macOS 10.15 Catalina o più recente) | **VinylRecord_Mac_Intel.dmg** oppure VinylRecord_Mac_Intel.zip |
| Mac con chip M1, M2, M3, M4… (macOS 12.3 o più recente) | **VinylRecord_Mac_AppleSilicon.dmg** oppure VinylRecord_Mac_AppleSilicon.zip |
| Aggiornamento (chi ha già la base 3, Windows e Mac) | **VinylRecord_App.zip** |
| Guida all'uso (PDF, 13 pagine, con le immagini) | **Guida_VinylRecord.pdf** |

Per sapere che Mac hai: menu Apple → Informazioni su questo Mac. "Chip Apple M…" = Apple Silicon, "Processore Intel…" = Intel.

**Windows:** avvia `VinylRecord_Setup.exe` e segui i passi: crea il collegamento nel menu Start (e, se vuoi, sul desktop), non chiede la password di amministratore e si disinstalla da Impostazioni → App. Se compare «Windows ha protetto il PC» scegli «Ulteriori informazioni» → «Esegui comunque» (il programma non è firmato). In alternativa estrai lo zip dove vuoi e avvia `VinylRecord.exe`.

**Mac:** apri il file `.dmg` e trascina la cartella VinylRecord su Applicazioni (oppure estrai lo zip e sposta la cartella col Finder), poi la prima volta tasto destro su VinylRecord.app → Apri → Apri (l'app non è firmata da Apple). Quando macOS chiede di usare il **microfono** rispondi OK: è il permesso per gli ingressi della scheda audio, senza il quale la registrazione esce muta. Se macOS dice che l'app "è danneggiata", apri il Terminale e scrivi `xattr -dr com.apple.quarantine ` seguito dalla cartella VinylRecord trascinata nella finestra, poi Invio.

## Cosa fa

- **Sorgente:** scheda audio (giradischi e apparecchi collegati agli ingressi); su Windows anche **suono del computer** (Windows 10 e 11) e **singola app**, per esempio Spotify o il browser (Windows 11); sul Mac **suono del Mac** e **singola app** (macOS 14.2 o più recente, niente da installare) oppure, su qualsiasi Mac dalla 10.13 (Catalina compreso), con il cavo virtuale **AudioLab Cavo**.
- **Driver:** ASIO (consigliato) e WASAPI esclusivo su Windows, Core Audio su Mac; scelta della scheda, della coppia di ingressi e della frequenza (44,1 – 192 kHz), con le sole frequenze che la scheda accetta.
- **Stabile:** se il driver non si apre il programma non si blocca e spiega il motivo in italiano (scheda occupata da un altro programma, frequenza non accettata, scheda scollegata…), con il pulsante Riprova. Se la scheda si scollega mentre registri, quanto registrato resta salvato.
- **Livelli:** indicatori con tenuta del picco, picco massimo, spie CLIP e **bilanciamento L/R** dal vivo (differenza media tra i canali sulla musica).
- **Registrazione** in WAV 24 bit o 32 bit float, scritta sul disco mentre si registra: anche se il programma o il computer si spengono di colpo, l'audio resta e viene riparato al successivo avvio.
- **Pausa / Riprendi** nello stesso file, con una dissolvenza di 10 ms ai punti di pausa contro i clic; **Scarta** sposta la registrazione nel cestino.
- **Bozze automatiche:** niente "salva progetto"; ogni registrazione si ritrova nell'elenco delle bozze.
- **Apri in AudioOptimizer:** dall'elenco delle bozze apre la registrazione in AudioOptimizer (dalla 1.8.1 già caricata) per restauro, divisione in brani e suono.
- **Esporta:** master in 24 bit o 32 bit float alla frequenza della registrazione (copia identica al bit se il formato è lo stesso), **copia CD 16 bit / 44,1 kHz** con ricampionamento di alta qualità (piatto fino a circa 20 kHz, oltre 100 dB di attenuazione sopra 22,05 kHz) e dither TPDF, e **MP3 320 kbps**. Master e copia CD in **WAV, FLAC o AIFF**. Con **Bilancia i canali** il canale più forte viene abbassato nei file esportati, misurando la differenza con un clic.

Le registrazioni vanno in `Documenti/AudioLab VinylRecord` (si può cambiare dal programma).

## Novità della 0.5.0 (Mac)

- **Corretto:** con «Suono del Mac» o un'app, scegliendo nel menu Frequenza 44,1, 88,2 o 96 kHz il menu tornava a 48 kHz, perché la cattura di macOS restava alla sua frequenza. Ora la cattura viene portata alla frequenza dell'uscita e resta quella scelta; se macOS non lo permette, VinylRecord lo scrive e registra alla frequenza vera.

## Novità della 0.4.9 (Windows)

- Con una **singola app** (Spotify, il browser…) il menu **Scheda** sceglie su quale uscita suona l'app: l'uscita predefinita di Windows, la scheda audio, Cavo 1, Cavo 2… come in Impostazioni → Audio → Mixer volume. La registrazione dell'app continua senza interruzioni, in digitale. Usa una funzione di Windows non documentata (la stessa di EarTrumpet): se Windows non la permette, VinylRecord lo dice e la registrazione va comunque.

## Novità della 0.4.8

- Con «Suono del computer», «Suono del Mac», un'app o il Cavo il menu **Driver** resta sceglibile: oltre a «Suono del computer» elenca i driver della scheda (WASAPI, ASIO, Core Audio…) e sceglierne uno riporta da solo alla sorgente «Scheda audio (ingressi)» con quel driver.

## Novità della 0.4.7 (Windows)

- **Suono del computer:** nel menu Scheda si sceglie quale uscita registrare, anche i cavi virtuali (per esempio Cavo 1 e Cavo 2 di AudioLoopBack), senza cambiare l'uscita predefinita di Windows. La scelta resta per le volte dopo.
- **Singola app:** nell'elenco ci sono le app che suonano su qualsiasi uscita, non solo su quella predefinita; la Scheda dice «qualsiasi uscita», perché l'app si registra ovunque suoni.
- Sul Mac Scheda e Frequenza restano libere come prima.

## Novità della 0.4.6

- **Corretto:** con «Suono del computer», «Suono del Mac», un'app o AudioLab Cavo la registrazione poteva essere etichettata con la frequenza dell'uscita (per esempio 44,1 kHz) mentre l'audio arrivava a un'altra (48 kHz): il file suonava più lento e più grave dell'8,8%. Ora VinylRecord registra alla frequenza vera della cattura e la mostra nel menu Frequenza. L'MP3 esce sempre a 44,1 kHz.
- Una registrazione venuta così si ripara senza perdite cambiando solo l'etichetta della frequenza (i campioni restano quelli).

## Novità della 0.4.5

- **Salvataggio automatico** (Informazioni → Impostazioni): alla fine di ogni registrazione VinylRecord salva da solo anche in **MP3 320 kbps**, **FLAC** (24 bit, frequenza della registrazione) o **WAV CD** (16 bit, 44,1 kHz), nella cartella Esportati. Con «Tieni solo il file salvato» la bozza va poi nel cestino. Mentre registri si scrive sempre la bozza WAV, che protegge la registrazione se il computer si blocca.
- La scheda Impostazioni scorre, così sta anche sugli schermi bassi.
- Vale per Windows e Mac.

## Novità della 0.4.4 (Mac)

- Con «Suono del Mac», un'app o AudioLab Cavo la **Frequenza** si sceglie: il menu mostra quelle che l'uscita del Mac accetta (44,1 / 48 / 88,2 / 96 kHz…) e cambiandola VinylRecord imposta l'uscita e riapre la cattura, sempre in digitale.
- Su Windows non cambia niente (il menu spiega dove si cambia la frequenza di Windows).

## Novità della 0.4.3 (Mac)

- «Suono del Mac» funziona anche se macOS blocca i file scaricati o se VinylRecord è avviato direttamente dal `.dmg`: il programma di cattura ora sta anche dentro l'app, e all'avvio VinylRecord toglie da solo il blocco dai suoi file.
- Se «Suono del Mac» non si può usare, nel menu Sorgente c'è scritto il motivo e cosa fare: macOS più vecchio della 14.2, app da sbloccare o da spostare in Applicazioni, `.dmg` da riscaricare, programma di cattura che non risponde.
- Se al primo avvio è stato negato il permesso del **Microfono**, VinylRecord lo dice in rosso aprendo la scheda audio o AudioLab Cavo (senza quel permesso macOS dà solo silenzio) e spiega dove riattivarlo.
- Su Windows non cambia niente.

## Novità dalla 0.3.7 alla 0.4.2 (Mac)

- **Suono del Mac e singole app** (Safari, Chrome con YouTube, Spotify…) con la cattura di macOS 14.2 o più recente: registrazione digitale, niente driver da installare. La prima volta macOS chiede il permesso di registrare l'audio di sistema.
- **AudioLab Cavo:** cavo audio virtuale per i Mac più vecchi, Catalina compreso. Si installa da Informazioni → Impostazioni (con la password di amministratore); scegliendo «Suono del Mac con AudioLab Cavo» VinylRecord mette da solo l'uscita «casse + Cavo», così senti e registri, e alla fine la rimette com'era. È fatto dal codice di BlackHole (Existential Audio, GPL-3.0), con nome e identificativi propri.
- Con il suono del Mac o un'app il menu **Scheda** sceglie l'uscita del Mac (casse, cuffie, scheda audio) senza passare dalle Impostazioni di Sistema.
- La finestra si allarga quanto serve al contenuto: niente più bordo sinistro tagliato al primo avvio.
- Su Windows non cambia niente.
- Sul Mac, chi ha una versione scaricata prima della 0.3.7 scarica una volta il `.dmg` (il permesso per l'audio di sistema sta dentro l'app); poi si torna ad aggiornare col pulsante **Aggiorna**.

## Novità dalla 0.3.4 alla 0.3.6

- **Installatori:** `VinylRecord_Setup.exe` per Windows (senza password di amministratore, collegamenti nel menu Start e sul desktop, disinstallazione da Impostazioni → App) e immagine disco `.dmg` per Mac. Gli zip restano disponibili.
- **Esportazione in FLAC, AIFF e MP3 320 kbps**, oltre al WAV; nei FLAC e negli MP3 il nome della bozza diventa il titolo del brano.
- **Bilancia i canali** in Esporta: il pulsante **Misura** confronta il livello medio di sinistro e destro sulla musica (le pause non contano) e propone la correzione; con la spunta il canale più forte viene abbassato nei file esportati. La registrazione nella bozza non cambia.
- Riga **Bilanciamento L/R** sotto i livelli, dal vivo: utile per regolare gli ingressi della scheda prima di registrare.
- Base 3 (aggiunge la libreria per FLAC, AIFF e MP3): chi ha la base 2 scarica una volta l'installatore o lo zip completo; poi si torna ad aggiornare col pulsante **Aggiorna**.

## Novità della 0.3.2 e 0.3.3

- Pulsante **Apri in AudioOptimizer** sotto le bozze; AudioOptimizer viene cercato da solo (accanto a VinylRecord, Documenti, Scrivania, Download, Applicazioni) oppure si indica una volta e viene ricordato (Informazioni → Impostazioni). Serve AudioOptimizer 1.8.1 o più recente per avere il file già caricato.
- I menu del riquadro Ingresso non si schiacciano più quando compare un messaggio lungo.
- La finestra si adatta agli schermi bassi (per esempio 1366×768): se lo spazio non basta il contenuto scorre.

## Novità della 0.3 e 0.3.1

- Menu **Sorgente** nel riquadro Ingresso.
- **Suono del computer (tutto)** su Windows 10 e 11: registra quello che esce dalle casse o dalle cuffie predefinite, in digitale (di solito 48 kHz); le pause del lettore diventano silenzio nel file.
- **Singole app** su Windows 11: nell'elenco compaiono le app che usano l'audio (con un pulsante per aggiornarlo); scegliendone una si registra solo il suo audio, senza notifiche né altre app. Su Windows 10 il menu lo segnala.
- La cattura la fa il piccolo programma `vr_cattura.exe` nella cartella app: la base resta la 2, l'aggiornamento arriva con il pulsante **Aggiorna**.
- Guida PDF con il nuovo capitolo «Registrare dal computer».

## Novità della 0.2.3

- Pulsante **Aggiorna** in alto a destra: controlla su GitHub se c'è una versione nuova e la installa con un clic (solo la cartella app, meno di 1 MB), poi riavvia il programma. Facoltativo il controllo silenzioso all'avvio. Da questa versione in poi non serve più scaricare gli aggiornamenti a mano.
- Pulsante **Informazioni** in alto a destra: versione e base, **Apri la guida (PDF)**, pagina su GitHub, crediti e licenza.
- Scheda **Impostazioni**: tema automatico, chiaro o scuro (utile sui Mac con macOS 10.15, dove l'automatico resta chiaro) il controllo degli aggiornamenti all'avvio e le cartelle di bozze ed esportazioni.
- Guida aggiornata.

## Novità della 0.2.2

- **Guida all'uso in PDF**, anche dentro i pacchetti.
- Finita un'esportazione, **Chiudi** diventa il pulsante principale; "Esporta di nuovo" si accende solo se cambi qualcosa.

Licenza GPL-3.0.
