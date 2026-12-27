"""File spaziali in ingresso e in uscita, con DuckDB. Si carica solo quando serve."""

import json
import tempfile
from pathlib import Path

from .errori import ErroreAFN, ErroreServizio, ErroreUso

WGS84 = "OGC:CRS84"
USCITE = {".gpkg": "GPKG", ".fgb": "FlatGeobuf", ".parquet": None}


def _connessione():
    import duckdb

    c = duckdb.connect()
    try:
        # La prima volta DuckDB scarica l'estensione, poi usa la copia locale
        c.execute("INSTALL spatial; LOAD spatial; SET geometry_always_xy = true")
    except duckdb.Error as e:
        raise ErroreServizio(
            "non riesco a installare l'estensione spatial di DuckDB, che si scarica la prima "
            f"volta da extensions.duckdb.org: {str(e).splitlines()[0]}"
        ) from e
    return c


def _testo(valore) -> str:
    return "'" + str(valore).replace("'", "''") + "'"


def _sorgente(c, file: Path, livello: str | None) -> str:
    """L'espressione SQL che legge il file. Più livelli senza una scelta sono un errore."""
    if file.suffix.lower() == ".parquet":
        if livello is not None:
            raise ErroreUso("livello non vale per i file Parquet")
        return f"read_parquet({_testo(file)})"
    trovati = c.execute(
        "SELECT unnest(list_transform(list_filter(layers, lambda x: len(x.geometry_fields) > 0), "
        "lambda x: x.name)) FROM st_read_meta(?)",
        [str(file)],
    ).fetchall()
    livelli = [n for (n,) in trovati]
    if not livelli:
        raise ErroreUso(f"{file} non è un file spaziale leggibile o non ha geometrie")
    if livello is None and len(livelli) > 1:
        raise ErroreUso(f"{file} ha più livelli, indica quale: {', '.join(livelli)}")
    if livello is not None and livello not in livelli:
        raise ErroreUso(f"{file} non ha il livello {livello}. Livelli: {', '.join(livelli)}")
    return f"st_read({_testo(file)}, layer={_testo(livello or livelli[0])})"


def leggi(file, livello: str | None = None) -> dict:
    """Le geometrie di un file spaziale come GeoJSON in WGS 84."""
    file = Path(file)
    with _connessione() as c:
        import duckdb

        try:
            sorgente = _sorgente(c, file, livello)
            colonne = c.execute(f"DESCRIBE SELECT * FROM {sorgente}").fetchall()
            geometrie = [(n, t) for n, t, *_ in colonne if t.startswith("GEOMETRY")]
            if len(geometrie) != 1:
                raise ErroreUso(f"{file} deve avere una colonna di geometrie, non {len(geometrie)}")
            nome, tipo = geometrie[0]
            if tipo == "GEOMETRY":
                raise ErroreUso(
                    f"{file} non dichiara il sistema di riferimento: aggiungilo al file "
                    "(per uno Shapefile manca il .prj)"
                )
            colonna = '"' + nome.replace('"', '""') + '"'
            righe = c.execute(
                f"SELECT st_asgeojson(st_transform(st_force2d({colonna}), '{WGS84}')) "
                f"FROM {sorgente} WHERE {colonna} IS NOT NULL AND NOT st_isempty({colonna})"
            ).fetchall()
        except duckdb.Error as e:
            raise ErroreUso(f"non riesco a leggere {file}: {str(e).splitlines()[0]}") from e
    return {"type": "GeometryCollection", "geometries": [json.loads(g) for (g,) in righe]}


def fondi(poligoni: list) -> list:
    """Unisce poligoni GeoJSON in WGS 84. ArcGIS esclude le parti coperte due volte."""
    multi = json.dumps(
        {
            "type": "GeometryCollection",
            "geometries": [{"type": "Polygon", "coordinates": p} for p in poligoni],
        }
    )
    with _connessione() as c:
        import duckdb

        try:
            (fuso,) = c.execute(
                "SELECT st_asgeojson(st_multi(st_collectionextract(st_union_agg("
                "st_makevalid(d.geom)), 3))) "
                "FROM (SELECT unnest(st_dump(st_geomfromgeojson(?))) d)",
                [multi],
            ).fetchone()
        except duckdb.Error as e:
            raise ErroreUso(f"poligoni non validi: {str(e).splitlines()[0]}") from e
    return json.loads(fuso)["coordinates"]


def controlla_uscita(file) -> Path:
    percorso = Path(file)
    if percorso.suffix.lower() not in USCITE:
        raise ErroreUso(
            f"estensione non ammessa: {file}. Ammesse: {', '.join(USCITE)}. "
            "Per altri formati converti il .gpkg con ogr2ogr"
        )
    if percorso.exists():
        raise ErroreUso(f"{file} esiste già e non lo sovrascrivo: scegli un altro nome")
    return percorso.resolve()


def salva(foto, file) -> str:
    """Scrive le foto, cercate con geometria=True, in GeoPackage, FlatGeobuf o GeoParquet.

    Il formato dipende dall'estensione. Coordinate in WGS 84. Non sovrascrive.
    Restituisce il percorso assoluto.
    """
    percorso = controlla_uscita(file)
    foto = list(foto)
    if not foto:
        raise ErroreUso("nessuna foto da salvare")
    if any(f.geometria is None for f in foto):
        raise ErroreUso("servono le geometrie: cerca con geometria=True")
    tipi = {"id": "BIGINT", "anno": "INTEGER", "scala": "INTEGER", "quota_m": "INTEGER"}
    tipi |= {"focale_mm": "DOUBLE", "centralita": "DOUBLE"}
    campi = list(foto[0].dizionario())
    schema = ", ".join(f"{n}: '{tipi.get(n, 'VARCHAR')}'" for n in [*campi, "geometria"])
    driver = USCITE[percorso.suffix.lower()]
    formato = f"FORMAT gdal, DRIVER '{driver}', SRS 'EPSG:4326'" if driver else "FORMAT parquet"
    with _connessione() as c:
        import duckdb

        try:
            percorso.parent.mkdir(parents=True, exist_ok=True)
            # Si scrive in una cartella provvisoria: un file interrotto non sembra completo
            with tempfile.TemporaryDirectory(dir=percorso.parent, prefix=".afn-") as provvisoria:
                righe = Path(provvisoria) / "foto.ndjson"
                with righe.open("w", encoding="utf-8") as f:
                    for x in foto:
                        d = x.dizionario() | {
                            "negativi": "; ".join(x.negativi) or None,
                            "geometria": json.dumps(x.geometria),
                        }
                        f.write(json.dumps(d, ensure_ascii=False) + "\n")
                pronto = Path(provvisoria) / percorso.name
                c.execute(
                    f"COPY (SELECT * EXCLUDE (geometria), "
                    f"st_setcrs(st_geomfromgeojson(geometria), '{WGS84}') AS geom "
                    f"FROM read_json({_testo(righe)}, format='newline_delimited', "
                    f"columns={{{schema}}})) TO {_testo(pronto)} ({formato})"
                )
                pronto.rename(percorso)
        except (OSError, duckdb.Error) as e:
            raise ErroreAFN(f"non riesco a scrivere {percorso}: {str(e).splitlines()[0]}") from e
    return str(percorso)
