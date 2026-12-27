# API del WebGIS AFN

Note ricavate il 27 dicembre 2026 interrogando il servizio e leggendo il codice pubblico dell'app. Non è documentazione ufficiale. I conteggi si riferiscono ai dati aggiornati dall'ICCD al 29 ottobre 2026.

## Indice

- Servizio dei fotogrammi
- Campi
- Ricerca geografica
- Ricerca per attributi
- Anteprime
- Fotoindici
- Indirizzi
- Valori mancanti e forme particolari
- Difetti noti nei dati
- Richiesta su eFoto
- Ricerca avanzata del WebGIS
- Condizioni d'uso

## Servizio dei fotogrammi

ArcGIS REST, sola lettura, senza token:

`https://iccd-geodati.cultura.gov.it/server/rest/services/Hosted/ftgm_4326/FeatureServer/0/query`

- 165.002 poligoni, uno per fotogramma.
- Massimo 2.000 record per chiamata; paginazione con `resultOffset`, `resultRecordCount` e `orderByFields=objectid`.
- Formati: `json`, `geojson`, `pbf`.
- Le coordinate native sono in EPSG:3857, nonostante il nome del livello. Usare `inSR` e `outSR`.
- Con poligoni lunghi usare POST.

## Campi

Tutti hanno il prefisso `ftgm_4326_`, tranne `objectid`.

| Campo | Contenuto |
|---|---|
| `voli_ente` | ente produttore (11 valori: AM, EIRA, ESACTA, IGM, IGNOTO, INCERTO, LW, RAF, SAF, USAAF, VB) |
| `voli_datx`, `voli_dyea`, `voli_dmon`, `voli_dday` | data del volo come testo, anno, mese, giorno |
| `voli_ttle` | titolo del volo |
| `stri_figm` | foglio IGM 1:100.000 (testo) |
| `stri_nust` | numero di strisciata (testo) |
| `ftgm_nust` | numero di fotogramma (testo) |
| `flat_ngtv_list` | numero di negativo AFN |
| `stri_scla`, `stri_quta`, `stri_flen`, `stri_cmra` | scala, quota in metri, focale in mm, macchina fotografica |
| `flat_supt_list` | supporti conservati |
| `flat_fles` | file già prodotti dalla scansione |
| `flat_min` | URL dell'anteprima, sul vecchio dominio |

## Ricerca geografica

Sempre con `spatialRel=esriSpatialRelIntersects`.

| Ricerca | Parametri | Caso di prova | Foto |
|---|---|---|---|
| Punto | `geometryType=esriGeometryPoint`, `geometry=lon,lat`, `inSR=4326` | `13.3615,38.1157` | 23 |
| Punto con buffer | come sopra, più `distance=1000`, `units=esriSRUnit_Meter` | stesso punto | 27 |
| Linea | `esriGeometryPolyline`, `paths` | `13.30,38.10` - `13.40,38.15` | 39 |
| Poligono | `esriGeometryPolygon`, `rings` | rettangolo `13.33,38.10,13.39,38.14` | 46 |
| Riquadro | `esriGeometryEnvelope` | stesso rettangolo | 46 |
| Comune | poligono ISTAT | Palermo (`PRO_COM` 82053) | 81 |

I confini comunali vengono dal servizio ISTAT, livello `Comuni2026`:

`https://geoportale.istat.it/server/rest/services/LimAmm/LimitiAmministrativi/MapServer/61/query`

Questi confini sono quelli generalizzati: Palermo ha 226 vertici, contro i 2.936 del file ISTAT dettagliato. Lo stesso geoportale pubblica quelli dettagliati, ma del 2021, in `Macro_Aree/Limiti25/MapServer/24`. Fra i servizi leggibili non ne ho trovati di più recenti; la cartella `macroaree` chiede un token e non è stata controllata. Foto trovate con i generalizzati 2026 e con i dettagliati 2021: Palermo 81 e 81, Roma 4.574 e 4.588, Bologna 1.277 e 1.281, Napoli 482 e 484, Matera 395 e 396.

Poligoni sovrapposti nello stesso oggetto danno risultati sbagliati: due riquadri 137 foto invece di 144, lo stesso poligono ripetuto due volte tutto il catalogo. Vanno fusi prima dell'invio. Con migliaia di poligoni sovrapposti il servizio risponde con un errore del database.

`distance` è geodetico: a 1, 3 e 10 km dà gli stessi conteggi di un cerchio geodetico inviato come poligono (differenza massima 2 su 2.130).

Per un punto il WebGIS ordina i risultati per «centralità»: distanza del punto dal bordo più vicino, divisa per il raggio del cerchio più grande inscritto nel fotogramma, in UTM. È alta da 0,6, media da 0,3. `afn` la calcola in Web Mercator: su 23 foto lo scarto massimo è 0,002. Per una linea, un'area o un punto con buffer il WebGIS usa invece la quota di area o di lunghezza coperta dalla foto, che `afn` non calcola.

## Ricerca per attributi

Clausole SQL nel parametro `where`, combinabili con la geometria.

| Filtro | Foto |
|---|---|
| `stri_figm='249'` | 128 |
| `stri_figm='249' AND voli_ente='VB'` | 53 |
| `... AND stri_nust='20'` | 13 |
| `... AND ftgm_nust='5796'` | 1 |
| `voli_dyea BETWEEN 1950 AND 1959` | 20.637 |
| `flat_min<>''` | 26.358 |

Nella tabella i campi sono senza prefisso per brevità. I valori possibili di un campo, con il conteggio, si ottengono con `groupByFieldsForStatistics` e `outStatistics`.

## Anteprime

Solo 26.358 foto su 165.002 (16%) hanno `flat_min`. L'URL punta a `afn.beniculturali.it`, che non risponde. Va riscritto tenendo la parte da `arcv_` in poi:

`https://iccd-geodati.cultura.gov.it/afn-webgis/img/thumbs/arcv_...`

Sono JPG con il lato lungo di circa 215 pixel (per esempio 115x215) e pesano circa 10 KB. Provate 15, tutte disponibili. Un file inesistente risponde 404 con una pagina HTML. `ftgm_id` identifica una foto in modo univoco: 165.002 valori diversi.

## Fotoindici

Catalogo di 6.723 documenti:

`https://iccd-geodati.cultura.gov.it/afn-webgis/img/fotoindici/catalogo-fotoindici.json`

Da un punto si ricava il foglio con il livello `Hosted/serie100_IGM/FeatureServer/0` (campo `sheet`), poi si filtra il catalogo su `folder.sheets`. Il file si scarica aggiungendo `path` (codificato) a `https://iccd-geodati.cultura.gov.it/afn-webgis/img/fotoindici/`.

Attenzione agli zeri: il catalogo usa `001`, il livello dei fotogrammi `1`. Per il foglio 249 i fotoindici sono 32.

- Ogni documento ha `id` (`fi-...`), `path`, `series`, `folder` (nome, `sheets`, titolo), `file` e `anomalies`. I nomi dei file sono tutti diversi.
- Per il foglio va usato `folder.sheets`, non `file.sheets`: in 47 documenti non coincidono, e in 23 il nome del file non riporta il foglio.
- I fogli doppi sono 7. Il catalogo ha due voci (`["133","134"]`), il livello `serie100_IGM` una sola (`133-134`).
- I file sono JPG. In un campione di 27 pesano da 3 a 14 MB.
- La [pagina dei fotoindici](https://iccd-geodati.cultura.gov.it/afn-webgis/?page=Fotoindici) legge solo questo catalogo. Il campo `series` lì si chiama «Fotogrammi rappresentati».
- La stessa pagina usa delle miniature: stesso `path`, ma sotto `https://iccd-geodati.cultura.gov.it/afn-webgis/img/fotoindici-miniature/`. Per `EIRA_249_PALERMO_01.jpg` è un JPG 480x444 da 119 KB, contro 10,7 MB dell'originale.
- Un fotoindice è una carta IGM con le posizioni dei fotogrammi segnate a mano: non è una foto e non ne mostra il contenuto.

## Indirizzi

Il WebGIS usa il geocodificatore mondiale di Esri (`findAddressCandidates`, `countryCode=ITA`).

## Valori mancanti e forme particolari

- Zero vuol dire «dato mancante» in anno, mese, giorno, scala, quota e focale. La stringa vuota negli altri campi.
- `voli_datx` è un testo con le parti ignote segnate da `?`, per esempio `1943-08-??` (27.986 foto).
- `flat_ngtv_list` può contenere due negativi separati da virgola (19 foto) ed è vuoto in 124.586.
- `stri_figm` può indicare due fogli (`133-134`) o avere una lettera (`14A`).
- Gli errori arrivano con HTTP 200 e un oggetto `error` nel corpo.
- Il catalogo arriva fino all'Eritrea, ma solo 7 foto sono fuori dal riquadro dell'Italia.

## Difetti noti nei dati

- 12 fotogrammi hanno anno 2044, probabilmente 1944.
- 2.809 fotogrammi hanno anno 0, cioè senza data.

## Richiesta su eFoto

«Copia elenco», nella cartella di lavoro del WebGIS, prepara il testo da incollare nel modulo di richiesta di eFoto. `afn.testo_efoto` lo riproduce: il test lo confronta con il testo copiato dal WebGIS il 27/12/2026 per 12 foto, scelte per avere date incomplete, dati mancanti e due negativi. L'esportazione in Excel ha gli stessi 13 campi. La cartella contiene al massimo 500 foto.

## Ricerca avanzata del WebGIS

Filtra per ente, foglio, strisciata, fotogramma, descrizione del volo, data (giorno preciso, mese e anno, solo anno, intervallo di date), scala media, quota di volo e lunghezza focale, anche solo nell'area visibile in mappa. «Importazione» usa un'area da file. Con un intervallo di date considera solo le date complete; un'opzione aggiunge quelle incomplete compatibili. `afn` include anche le incomplete che ricadono per intero nel periodo, per esempio `1943-08-??` in agosto 1943.

Il dato manca in 8.790 foto per la scala, 133.701 per la quota e 23.715 per la focale.

## Condizioni d'uso

Nel livello dei fotogrammi non è indicata una licenza. Le immagini hanno condizioni proprie, descritte nella [guida utente](https://iccd-geodati.cultura.gov.it/afn-webgis/docs/GUIDA%20UTENTE2026.pdf).
