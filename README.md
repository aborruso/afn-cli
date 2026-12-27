# afn-cli

CLI e libreria Python per cercare le fotografie aeree catalogate dall'Aerofototeca Nazionale (AFN) dell'ICCD, Istituto Centrale per il Catalogo e la Documentazione del Ministero della Cultura.

Interroga lo stesso servizio pubblico usato dal [WebGIS AFN](https://iccd-geodati.cultura.gov.it/afn-webgis/): circa 165.000 foto, quasi tutte dal 1941 agli anni Settanta. Restituisce i dati delle foto, scarica le anteprime, quando ci sono, ed elenca e scarica i fotoindici. Le foto in alta risoluzione si chiedono all'ICCD tramite [eFoto](https://efotoiccd.cultura.gov.it/).

Progetto non ufficiale.

## Installazione

Serve Python 3.12 o successivo. Le dipendenze sono DuckDB, che legge e scrive i file spaziali, e portalocker. Al primo uso con un file spaziale DuckDB scarica la sua estensione `spatial`, circa 100 MB.

```bash
uv tool install git+https://github.com/aborruso/afn-cli
```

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

Come funziona il servizio: [docs/api.md](docs/api.md). Requisiti della CLI: [docs/requisiti-cli-agenti.md](docs/requisiti-cli-agenti.md). Piano: [tasks/todo.md](tasks/todo.md).

Licenza del codice: MIT.
