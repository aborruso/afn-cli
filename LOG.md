# LOG

## 2026-12-27

- Creato il progetto: note sull'API del WebGIS AFN (`docs/api.md`) e piano in attesa di approvazione (`tasks/todo.md`)
- Aggiunti due requisiti: help sufficiente a un agente AI (`docs/requisiti-cli-agenti.md`, testo già usato per alice-pdf) e doppia forma CLI più libreria Python
- Fase 1: `afn cerca` e `afn valori`, con la libreria `import afn`. Solo libreria standard al posto di typer, per avere help ed errori scritti a mano
- Prova di accettazione con un agente nuovo e solo l'help: cinque compiti su cinque riusciti al primo tentativo. Dai suoi appunti: provincia accanto ai comuni omonimi, avviso corretto quando lo zero dipende da `--con-anteprima`, foto senza data segnalate anche da `afn valori`, ordine per data completa, sigle degli enti spiegate
- Repo pubblico: https://github.com/aborruso/afn-cli
- Seconda prova con un altro agente e altri compiti: cinque su cinque. Ritocchi all'help su foto senza data, buffer, eFoto e risultati vuoti
- Fase 2: `afn anteprima` (per id, al massimo 50) e `afn fotoindici` (elenco per foglio, punto o id; scarico solo con `--scarica`), con le funzioni di libreria equivalenti
- Confini dei comuni: il livello ISTAT usato è quello generalizzato 2026. Il geoportale ha anche i dettagliati, ma del 2021 (`docs/api.md`)
- Prova di accettazione della fase 2 con un agente nuovo e solo l'help: cinque compiti su cinque al primo tentativo. Dai suoi appunti: come scegliere una serie di fotoindici, fogli doppi, file già presenti segnalati anche nell'avanzamento
- Fase 2b: DuckDB come prima dipendenza. `--file` e `--livello` al posto di `--geojson`, `--uscita` in GeoPackage, FlatGeobuf e GeoParquet. DuckDB si carica solo con questi file; il GeoJSON in ingresso resta con la libreria standard
- Corretto un errore presente dalla fase 1: poligoni sovrapposti nello stesso GeoJSON davano risultati sbagliati (137 foto invece di 144, o tutto il catalogo). Ora vengono fusi prima dell'invio
- Le richieste partono una alla volta su tutta la macchina, come in osservaprezzi e opensdmx, per non mettere in difficoltà il servizio
- Prova di accettazione dei file spaziali con un agente nuovo: sette compiti su sette al primo tentativo. Dai suoi appunti: `--uscita` salva tutte le foto se non c'è `--max`
- Ultima prova di accettazione, con un altro agente: sette compiti su sette. Corretto quello che ha trovato: i nomi simili ora tollerano accenti mancanti e refusi (`Forli` proponeva solo Forlimpopoli)
- Versione 0.2.0
- Fase 3: `--formato efoto` e filtro `--id`. Il testo è identico a «Copia elenco» del WebGIS, confrontato su 12 foto nel sito vero
- Filtri della ricerca avanzata del WebGIS: `--data`, `--volo`, `--scala`, `--quota`, `--focale`. Con `--data` entrano solo le foto di certo nel periodo, e un avviso dice quante potrebbero rientrarci
- `afn fotoindici --scarica --miniature`: versioni da circa 100 KB, trovate nella pagina dei fotoindici del WebGIS
- `--senza-data` e `--ordine centralita`, con la formula del WebGIS: su 23 foto lo scarto massimo è 0,002
- `--indirizzo` tolto dal piano: bastano le coordinate
- Prova di accettazione della fase 3 con un agente nuovo: sette compiti su sette, sei al primo tentativo. Corretto quello che ha trovato: `--scala`, `--quota` e `--focale` ora dichiarano quante foto scartano perché manca il dato
- Versione 0.3.0
- README: sezione `Agent quickstart`, un prompt da incollare in un agente AI (START-001 di agent-ready-data-tools). Provato con Claude Code 2.1.358 e Sonnet in tre casi: `afn` presente, assente, nessuno strumento. Non provati: altri agenti, aggiornamento da una versione vecchia, percorso intero dalla conferma dell'installazione alla ricerca
- `--json` insieme a un altro `--formato`: il messaggio di errore ora dice che `--json` equivale a `--formato json` e di usarne uno solo
- Fase 4: help in JSON con `afn --help --json` e `afn COMANDO --help --json` (`src/afn/descrizione.py`), per HELP-002 di agent-ready-data-tools. Nomi e scelte dal parser, descrizioni ed esempi dall'help testuale; vincoli, campi ed effetti dichiarati a parte e verificati dai test
- Prova di accettazione della fase 4 con due agenti nuovi: cinque compiti su cinque al primo tentativo, tutti e due. Dai loro appunti: errore «troppi valori», `--ente` in minuscolo, `--max` con `--uscita`, file già esistenti e testo senza risultati ora dichiarati nel JSON
- Versione 0.4.0
- Help in JSON: dichiarato fra i vincoli che `--livello` non vale con i file GeoJSON e GeoParquet. Prima era solo nella descrizione
- Versione 0.4.1, la prima su PyPI: https://pypi.org/project/afn-cli/. Metadati, link assoluti nel README, sorgenti limitati a codice e test. Installata da PyPI e provata con Python 3.12 e 3.14
