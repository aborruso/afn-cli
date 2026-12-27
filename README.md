# afn-cli

CLI e libreria Python per cercare le fotografie aeree catalogate dall'Aerofototeca Nazionale (AFN) dell'ICCD, Istituto Centrale per il Catalogo e la Documentazione del Ministero della Cultura.

Interroga lo stesso servizio pubblico usato dal [WebGIS AFN](https://iccd-geodati.cultura.gov.it/afn-webgis/): circa 165.000 foto, quasi tutte dal 1941 agli anni Settanta. Restituisce i dati delle foto, scarica le anteprime, quando ci sono, ed elenca e scarica i fotoindici. Le foto in alta risoluzione si chiedono all'ICCD tramite [eFoto](https://efotoiccd.cultura.gov.it/).

Progetto non ufficiale.

## Agent quickstart

Copia e incolla questo prompt in un agente AI che possa eseguire comandi, senza installare prima skill o server MCP: controlla se `afn` c'è, chiede conferma prima di installarlo, fa una ricerca reale e propone come proseguire.

Non serve installare nulla prima: se manca, `afn` lo installa l'agente, dopo la tua conferma. Per farlo a mano, vedi la sezione «Installazione».

```text
Aiutami a usare afn-cli (https://github.com/aborruso/afn-cli), una CLI Python non ufficiale che cerca nel catalogo online dell'Aerofototeca Nazionale (ICCD, Ministero della Cultura), senza modificarlo: circa 165.000 fotografie aeree storiche, quasi tutte dal 1941 agli anni Settanta. Restituisce i dati delle foto e, quando c'è, una piccola anteprima. Le foto in alta risoluzione si chiedono all'ICCD.

Procedi così:
1. Esegui `afn --version`. Se risponde `afn 0.4.0` o una versione successiva, la CLI è già installata: non chiedermi nulla e vai al punto 3.
2. Se manca o è più vecchia e l'ambiente lo permette, chiedimi conferma e installala con `uv tool install afn-cli`, oppure aggiornala con `uv tool upgrade afn-cli`. Serve Python 3.12 o successivo. Se manca `uv`, chiedimi se installarlo seguendo https://docs.astral.sh/uv/getting-started/installation/. Il pacchetto si chiama `afn-cli`: `afn`, su PyPI, è un'altra cosa. Poi ripeti `afn --version`.
3. Leggi `afn --help`. È pensato per gli agenti, quindi usalo come guida principale e apri il `--help` di ogni comando prima di usarlo.
4. Fai una sola ricerca di prova: `afn cerca --comune Palermo --max 3 --json`. A dicembre 2026 `totale` era 81; se il catalogo è stato aggiornato può essere diverso. Mostrami il totale e, per ogni foto, data, ente, scala, titolo del volo e se ha un'anteprima.
5. Solo alla fine, in un unico messaggio, chiedimi quale luogo e quale periodo mi interessano e proponimi due o tre ricerche possibili. Se poi scelgo delle foto da chiedere all'ICCD, prepara il testo con `--formato efoto` e, per le foto senza anno, aggiungi il titolo del volo, come spiega l'help: la richiesta la invio io da https://efotoiccd.cultura.gov.it/.

Regole:
- Zero risultati non vuol dire che la foto non esista: il catalogo online è solo una parte dell'archivio. Dimmelo.
- Le foto trovate toccano l'area cercata, ma possono non coprirla tutta.
- `--anni` esclude le foto senza data: riportami quante sono, se la CLI lo segnala.
- Le coordinate si scrivono longitudine,latitudine. Se più comuni hanno lo stesso nome, chiedimi quale.
- Il catalogo non indica una licenza per i dati: dimmelo, senza dedurne tu le condizioni d'uso. Per le immagini valgono le condizioni dell'ICCD: https://iccd-geodati.cultura.gov.it/afn-webgis/docs/GUIDA%20UTENTE2026.pdf
- Il servizio è di un ente pubblico: non scaricare in blocco le anteprime o l'intero catalogo.
- Per il resto segui https://github.com/aborruso/afn-cli/blob/main/README.md

Mostrami i comandi usati e i risultati reali, con la fonte, le date disponibili e i limiti. Se installazione, rete o esecuzione non sono disponibili, dimmi cosa è bloccato e dammi i comandi documentati da lanciare a mano. Non inventare risultati e non dire di aver eseguito ciò che non hai eseguito. Rispondimi nella mia lingua.
```

## Installazione

Serve Python 3.12 o successivo. Le dipendenze sono DuckDB, che legge e scrive i file spaziali, e portalocker. Al primo uso con un file spaziale DuckDB scarica la sua estensione `spatial`, circa 100 MB.

```bash
uv tool install afn-cli
```

Il pacchetto su PyPI si chiama `afn-cli`, il comando `afn`. Il pacchetto `afn` è un altro progetto.

## Uso da terminale

```bash
afn cerca --comune Palermo --conta
afn cerca --punto 13.3615,38.1157 --buffer 1000 --json
afn cerca --comune Roma --anni 1943-1945 --con-anteprima --max 0 --formato csv
afn valori anno --comune Palermo
afn cerca --comune Roma --data 1943-08 --scala 10000-30000
afn cerca --punto 13.3615,38.1157 --ordine centralita --max 5
afn cerca --comune Bologna --senza-data --json
afn cerca --id 156937,123884 --formato efoto
afn cerca --comune Palermo --uscita palermo.gpkg
afn cerca --file palermo.gpkg --anni 1943-1945 --conta
afn anteprima 165995 --cartella anteprime
afn fotoindici --foglio 249
afn fotoindici --foglio 249 --scarica --miniature --cartella miniature
afn fotoindici --id fi-6c7b4a8c0db8 --scarica
```

`afn --help` e l'help di ogni comando descrivono opzioni, output ed errori. L'help è pensato per bastare anche a un agente AI.

Per i programmi che guidano più strumenti lo stesso help è anche in JSON: `afn --help --json` dà l'indice, `afn COMANDO --help --json` descrive un comando con opzioni, vincoli, output, effetti e codici di uscita.

## Uso da Python

```python
import afn

foto = afn.cerca(punto=(13.3615, 38.1157), buffer=1000, ente="VB")
foto.totale
foto[0].anno, foto[0].negativi, foto[0].anteprima

afn.conta(comune="Palermo").totale
afn.valori("ente", comune="Palermo")

print(afn.testo_efoto(afn.cerca(id=[156937, 123884])))
afn.salva(afn.cerca(comune="Palermo", geometria=True), "palermo.gpkg")

afn.scarica_anteprime([165995, 165996], "anteprime")
mappe = afn.fotoindici(foglio="249")
afn.scarica_fotoindice(mappe[0], "fotoindici")
```

`cerca` restituisce tutte le foto; `massimo=100` ne limita il numero e `geometria=True` aggiunge il poligono. Gli errori sono `afn.ErroreUso` e `afn.ErroreServizio`.

## Da sapere

- Il catalogo online è solo una parte dell'archivio: zero risultati non vuol dire che la foto non esista.
- La ricerca trova le foto che toccano l'area, non solo quelle che la coprono.
- Le richieste ai servizi partono una alla volta e ad almeno mezzo secondo l'una dall'altra, anche fra più comandi o thread sulla stessa macchina. Lanciarne tanti insieme non serve.
- Solo il 16% delle foto ha un'anteprima.
- `--formato efoto` prepara il testo da incollare nella richiesta su eFoto, uguale a quello di «Copia elenco» del WebGIS. La richiesta va inviata a mano dal sito.
- Un fotoindice è una carta con le posizioni dei fotogrammi, non una foto. Ogni file pesa di solito 3-14 MB.
- Il servizio non indica una licenza per i dati. Le immagini hanno condizioni proprie, descritte nella [guida dell'ICCD](https://iccd-geodati.cultura.gov.it/afn-webgis/docs/GUIDA%20UTENTE2026.pdf).

## Sviluppo

```bash
uv run pytest           # senza rete
uv run pytest -m rete   # contro il servizio vero
```

Come funziona il servizio: [docs/api.md](https://github.com/aborruso/afn-cli/blob/main/docs/api.md). Requisiti della CLI: [docs/requisiti-cli-agenti.md](https://github.com/aborruso/afn-cli/blob/main/docs/requisiti-cli-agenti.md). Piano: [tasks/todo.md](https://github.com/aborruso/afn-cli/blob/main/tasks/todo.md).

Licenza del codice: MIT.
