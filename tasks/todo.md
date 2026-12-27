# Piano: afn-cli

Stato: approvato il 27/12/2026. Fase 1 conclusa, prova di accettazione superata (vedi `LOG.md`). Prossima: fase 2.

Obiettivo: cercare le foto dell'Aerofototeca Nazionale da riga di comando e ottenere i dati già pronti per la richiesta su eFoto.

Base tecnica: Python 3.12, solo libreria standard (`argparse` con help scritto a mano, come alice-pdf), gestione con `uv`, test con `pytest`.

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

- [ ] `afn anteprima` scarica le miniature con l'URL corretto → verify: JPG valido; messaggio chiaro se la foto non ce l'ha
- [ ] `afn fotoindici` elenca e scarica per punto o foglio → verify: 32 per il foglio 249

## Fase 3 - Richiesta e rifinitura

- [ ] Filtro `--senza-data` → verify: 2.809 foto in tutto il catalogo, 1 a Bologna
- [ ] Uscita `efoto`: ente, data, foglio, strisciata, fotogramma, negativo → verify: confronto con l'Excel esportato dalla cartella di lavoro del WebGIS
- [ ] `--indirizzo` → verify: «Palermo» cade nel comune di Palermo
- [ ] Ordinamento per centralità → verify: stessi valori del WebGIS (0,804 per la foto 41 del 1943)
- [ ] README con esempi provati → verify: ogni comando del README eseguito

## Accettazione, alla fine di ogni fase

- Fase 1: superata due volte il 27/12, con agenti e compiti diversi (`LOG.md`)
- [ ] Un agente nuovo, con solo il nome del comando e un compito concreto, riesce al primo tentativo leggendo solo l'help → verify: esito e punti ambigui annotati in `LOG.md`
- [ ] Se sbaglia, si corregge l'help o la CLI e si ripete con un altro agente nuovo

## Fuori dal piano

- Scaricare in blocco le anteprime
- Automatizzare l'invio delle richieste su eFoto

## Decisioni

- Nome `afn-cli`, comando `afn`, repo pubblico `aborruso/afn-cli`
- Nominatim per gli indirizzi, licenza MIT, help e nomi in italiano

## Domande aperte

Nessuna.
