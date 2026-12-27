# Piano: afn-cli

Stato: approvato il 27/12/2026. Tutte le fasi concluse, prove di accettazione superate (vedi `LOG.md`).

Obiettivo: cercare le foto dell'Aerofototeca Nazionale da riga di comando e ottenere i dati già pronti per la richiesta su eFoto.

Base tecnica: Python 3.12, libreria standard più DuckDB per i file spaziali (`argparse` con help scritto a mano, come alice-pdf), gestione con `uv`, test con `pytest`.

## Requisiti

1. **CLI usabile da un agente AI con il solo `--help`**, secondo `docs/requisiti-cli-agenti.md`. In breve: help completo su ogni sottocomando, `--json` ovunque, risultati su stdout e messaggi su stderr, uscite 0/1/2, prefissi di errore stabili, nessuna domanda all'utente, nessun taglio silenzioso.
2. **CLI e libreria Python insieme.** La logica sta tutta nella libreria; la CLI legge gli argomenti, chiama la libreria e formatta. Ogni comando ha una funzione pubblica equivalente.

Forma della libreria:

```python
import afn

foto = afn.cerca(punto=(13.3615, 38.1157), buffer=1000, ente="VB")
foto[0].anno, foto[0].negativi, foto[0].anteprima
```

- La libreria non stampa e non chiude il programma: restituisce oggetti tipizzati e solleva eccezioni proprie (`ErroreUso`, `ErroreServizio`), che la CLI traduce nelle uscite 2 e 1.

Casi in cui un agente può sbagliare, da dichiarare nell'help:

- Le foto trovate toccano l'area, non la coprono per intero.
- Una ricerca per anni non trova le 2.809 foto senza data.
- Il catalogo online è una selezione: zero risultati non vuol dire che la foto non esista. Vanno guardati anche i fotoindici.
- L'84% delle foto non ha l'anteprima.
- L'ordine delle coordinate è longitudine, latitudine.
- Comune o indirizzo ambiguo: errore con l'elenco delle possibilità, mai una scelta implicita.

## Fase 1 - Ricerca

- [x] Pacchetto con libreria e comando → verify: `import afn` e `afn --help` funzionano dopo `uv tool install` e in un ambiente pulito. Esito: fatto il 27/12, provato con `uv tool install` e in un ambiente nuovo
- [x] Libreria che interroga il servizio, con paginazione → verify: il foglio con più di 2.000 foto, se esiste, o un ente intero (VB, 16.425) torna completo e senza doppioni. Esito: VB 16.425 righe e id tutti diversi, verificato con DuckDB; test sul foglio 150 (3.738)
- [x] `afn cerca` per punto, riquadro e file GeoJSON, con buffer → verify: i conteggi di `docs/api.md` (23, 27, 46). Esito: 23, 27 e 46; il buffer del server è geodetico, controllato con cerchi calcolati a parte
- [x] `afn cerca --comune` → verify: Palermo dà 81. Esito: 81
- [x] Filtri per ente, anni, foglio, strisciata, fotogramma, negativo, solo con anteprima → verify: i conteggi di `docs/api.md`. Esito: conteggi uguali a `docs/api.md`
- [x] Uscita in testo, `--json`, CSV e GeoJSON → verify: il CSV si apre in DuckDB, il GeoJSON in terrio, con lo stesso numero di righe; `--json` è valido anche con zero risultati. Esito: DuckDB e terrio leggono 81 righe per Palermo
- [x] Validazione prima della rete, uscite 0/1/2, messaggi su stderr → verify: test automatici senza rete per ogni codice. Esito: 57 test senza rete
- [x] Help di ogni comando → verify: un test controlla che ogni opzione e ogni codice di uscita sia descritto; ogni esempio eseguito così com'è. Esito: `tests/test_cli.py` e `tests/test_rete.py`
- [x] Parità fra CLI e libreria → verify: stessi risultati per ogni caso di prova di `docs/api.md`. Esito: `tests/test_rete.py`
- [x] `afn valori <campo>` per ente e foglio → verify: 11 enti, 266 fogli. Esito: 11 enti; aggiunti anche anno e strisciata

## Fase 2 - Immagini

Scelte: `anteprima` riceve gli id delle foto, al massimo 50, non un'area (lo scarico in blocco è fuori dal piano). `fotoindici` di base elenca soltanto, perché un file pesa 3-14 MB; `--scarica` va chiesto. I file già presenti si saltano.

- [x] Scarico in `servizio.py`, con gli stessi tentativi delle ricerche → verify: test senza rete su 404, risposta che non è un JPG, file già presente, nessun file parziale. Esito: fatto il 27/12, `tests/test_cli.py`
- [x] `afn anteprima` scarica le miniature con l'URL corretto → verify: JPG valido; messaggio chiaro se la foto non ce l'ha. Esito: fatto il 27/12, due JPG di Roma scaricati; per Palermo uscita 1 con l'id senza anteprima
- [x] `afn fotoindici` elenca e scarica per punto, foglio o id → verify: 32 per il foglio 249, anche dal punto; il foglio 133 trova la cartella 133-134; un file vero scaricato. Esito: fatto il 27/12, 32 da foglio e da punto, 42 per il 133, un JPG da 9,8 MB
- [x] Help, funzioni di libreria equivalenti, README e `docs/api.md` → verify: test sull'help, ogni esempio eseguito. Esito: fatto il 27/12, 86 test senza rete e 21 con la rete

## Fase 2b - File spaziali con DuckDB (approvata il 27/12)

Misure del 27/12 con DuckDB 2.0.1: libreria 66 MB, estensione `spatial` 104 MB, scaricata da DuckDB al primo uso in 2,4 secondi. Lettura di uno Shapefile in EPSG:32632 con riproiezione: 81 foto per Palermo, come con `--comune`. Scrittura riuscita in GeoPackage, FlatGeobuf e Shapefile.

- [x] `--file FILE` al posto di `--geojson`: ogni formato letto da `st_read` più GeoParquet, con riproiezione dal sistema di riferimento del file → verify: lo stesso confine in Shapefile EPSG:32632, GeoPackage, GeoParquet e GeoJSON dà 81. Esito: fatto il 27/12, 81 anche da KML; `--geojson` tolto
- [x] Errore, mai una scelta implicita, se il file non dichiara il sistema di riferimento o ha più livelli (`--livello`) → verify: test per i due casi, uscita 2. Esito: fatto il 27/12, `tests/test_spaziale.py`
- [x] `--uscita FILE` per GeoPackage, FlatGeobuf e GeoParquet, formato dall'estensione; non sovrascrive → verify: 81 righe rilette, coordinate in ordine longitudine, latitudine. Esito: fatto il 27/12, tre formati riletti anche con terrio; Roma, 4.574 foto, in 3 secondi
- [x] DuckDB caricato solo quando serve → verify: `afn --help` e le ricerche senza file non lo importano. Esito: fatto il 27/12, `tests/test_cli.py`
- [x] Una richiesta alla volta su tutta la macchina, per CLI e libreria, a mezzo secondo l'una dall'altra → verify: tre processi e tre thread insieme non si sovrappongono. Esito: fatto il 27/12, `src/afn/turno.py`, `tests/test_turno.py`
- [x] Poligoni sovrapposti fusi prima dell'invio, errore presente dalla fase 1 → verify: due riquadri sovrapposti danno le stesse foto dell'unione. Esito: fatto il 27/12, 144 invece di 137
- [x] Help: file scritti, scarico dell'estensione al primo uso, connessione a extensions.duckdb.org; README → verify: test sull'help, prova con un agente nuovo. Esito: fatto il 27/12, due agenti nuovi, sette compiti su sette ciascuno

## Fase 3 - Richiesta e rifinitura

- [x] Filtro `--senza-data` → verify: 2.809 foto in tutto il catalogo, 1 a Bologna. Esito: fatto il 27/12, 2.809 e 1
- [x] Uscita `efoto` e filtro `--id` → verify: testo uguale a «Copia elenco» del WebGIS, che ha gli stessi campi dell'Excel. Esito: fatto il 27/12, identico al testo copiato dal WebGIS per 12 foto, `tests/efoto_atteso.txt`
- [x] Filtri della ricerca avanzata del WebGIS che mancano: descrizione del volo, data (giorno, mese e anno, intervallo di date), scala, quota, focale → verify: stessi conteggi del servizio interrogato a mano. Esito: fatto il 27/12, `--data`, `--volo`, `--scala`, `--quota`, `--focale`; date confrontate con un calcolo in Python sul foglio 249, `tests/test_rete.py`
- [x] Miniature dei fotoindici con `--scarica --miniature` → verify: 32 JPG per il foglio 249. Esito: fatto il 27/12
- [x] `--indirizzo`: superata, tolta dal piano il 27/12. Bastano le coordinate con `--punto`
- [x] Ordinamento per centralità, `--ordine centralita` → verify: stessi valori del WebGIS. Esito: fatto il 27/12, 23 foto a Palermo lette dal WebGIS, scarto massimo 0,002. Il valore 0,804 del piano non è stato riprovato: manca il punto a cui si riferiva
- [x] README con esempi provati → verify: ogni comando del README eseguito. Esito: fatto il 27/12, `tests/test_rete.py` li esegue

## Fase 4 - Help in JSON

- [x] `afn --help --json` e `afn COMANDO --help --json`, `src/afn/descrizione.py` → verify: JSON valido, uscita 0, stesso risultato con le opzioni in ogni ordine; comando inesistente uscita 2 e stdout vuoto. Esito: fatto il 27/12, `tests/test_descrizione.py`
- [x] Testo e JSON non divergono → verify: opzioni uguali a quelle del parser, testi presenti alla lettera nell'help. Esito: fatto il 27/12, `tests/test_descrizione.py`
- [x] Vincoli dichiarati veri → verify: combinazioni vietate con uscita 2, ammesse fino alla richiesta di rete. Esito: fatto il 27/12, `tests/test_descrizione.py`
- [x] Prova di accettazione con un agente nuovo che ha solo la CLI → verify: esito in `LOG.md`. Esito: fatto il 27/12, due agenti nuovi, cinque compiti su cinque ciascuno


## Accettazione, alla fine di ogni fase

- Fase 1: superata due volte il 27/12, con agenti e compiti diversi (`LOG.md`)
- Fase 2: superata il 27/12 (`LOG.md`)
- Fase 2b: superata due volte il 27/12, con agenti diversi (`LOG.md`)
- Fase 3: superata il 27/12 (`LOG.md`)
- Fase 4: superata due volte il 27/12, con agenti e compiti diversi (`LOG.md`)
- [ ] Un agente nuovo, con solo il nome del comando e un compito concreto, riesce al primo tentativo leggendo solo l'help → verify: esito e punti ambigui annotati in `LOG.md`
- [ ] Se sbaglia, si corregge l'help o la CLI e si ripete con un altro agente nuovo

## Fuori dal piano

- Scaricare in blocco le anteprime
- Automatizzare l'invio delle richieste su eFoto

## Decisioni

- Nome `afn-cli`, comando `afn`, repo pubblico `aborruso/afn-cli`
- Niente ricerca per indirizzo (27/12), licenza MIT, help e nomi in italiano

## Domande aperte

Nessuna.
