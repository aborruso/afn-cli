"""Aree di ricerca: da punto, riquadro, GeoJSON o comune ai parametri ArcGIS."""

import json
import re
import unicodedata
from difflib import SequenceMatcher
from itertools import pairwise
from pathlib import Path

from . import spaziale
from .errori import ErroreServizio, ErroreUso
from .servizio import COMUNI, PROVINCE, interroga

SR = {"wkid": 4326}
# Il servizio ha risposto in 4 secondi con 5,2 milioni di caratteri, il massimo provato
MAX_GEOMETRIA = 5_500_000


def _controlla(lon: float, lat: float) -> None:
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ErroreUso(f"coordinate {lon},{lat} fuori dai limiti: servono gradi WGS 84")


def da_punto(punto) -> dict:
    lon, lat = punto
    _controlla(lon, lat)
    return {"geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint"}


def da_riquadro(riquadro) -> dict:
    ovest, sud, est, nord = riquadro
    _controlla(ovest, sud)
    _controlla(est, nord)
    if ovest >= est or sud >= nord:
        raise ErroreUso("riquadro non valido: l'ordine è ovest,sud,est,nord")
    return {
        "geometry": f"{ovest},{sud},{est},{nord}",
        "geometryType": "esriGeometryEnvelope",
    }


def _orario(anello: list) -> bool:
    return sum((b[0] - a[0]) * (b[1] + a[1]) for a, b in pairwise(anello)) > 0


def _anelli(poligono: list) -> list:
    """ArcGIS vuole l'anello esterno in senso orario e i buchi in senso antiorario."""
    return [a if _orario(a) == (i == 0) else a[::-1] for i, a in enumerate(poligono)]


def _geometrie(oggetto: dict) -> list[dict]:
    tipo = oggetto.get("type")
    if tipo == "FeatureCollection":
        return [g for f in oggetto["features"] for g in _geometrie(f)]
    if tipo == "Feature":
        return _geometrie(oggetto["geometry"]) if oggetto.get("geometry") else []
    if tipo == "GeometryCollection":
        return [g for parte in oggetto["geometries"] for g in _geometrie(parte)]
    return [oggetto]


def da_geojson(origine) -> dict:
    """Accetta un percorso o un oggetto GeoJSON già letto. Più geometrie vengono unite."""
    if not isinstance(origine, dict):
        try:
            origine = json.loads(Path(origine).read_text(encoding="utf-8-sig"))
        except OSError as e:
            raise ErroreUso(f"non riesco a leggere {origine}: {e.strerror}") from e
        except ValueError as e:
            raise ErroreUso(f"{origine} non è un file GeoJSON valido") from e
    punti, linee, poligoni = [], [], []
    try:
        for g in _geometrie(origine):
            c = g["coordinates"]
            match g["type"]:
                case "Point":
                    punti.append(c)
                case "MultiPoint":
                    punti += c
                case "LineString":
                    linee.append(c)
                case "MultiLineString":
                    linee += c
                case "Polygon":
                    poligoni.append(c)
                case "MultiPolygon":
                    poligoni += c
                case altro:
                    raise ErroreUso(f"tipo di geometria non ammesso: {altro}")
        anelli = [a for p in poligoni for a in p]
        for lon, lat, *_ in [*punti, *(v for parte in linee + anelli for v in parte)]:
            _controlla(lon, lat)
    except (KeyError, TypeError, ValueError, IndexError, AttributeError) as e:
        raise ErroreUso("GeoJSON non valido o senza geometrie leggibili") from e
    if len(poligoni) > 1:
        poligoni = spaziale.fondi(poligoni)
    anelli = [a for p in poligoni for a in _anelli(p)]
    presenti = [
        (tipo, chiave, valori)
        for tipo, chiave, valori in (
            ("esriGeometryMultipoint", "points", punti),
            ("esriGeometryPolyline", "paths", linee),
            ("esriGeometryPolygon", "rings", anelli),
        )
        if valori
    ]
    if len(presenti) != 1:
        raise ErroreUso(
            "l'area deve contenere solo punti, solo linee o solo poligoni"
            if presenti
            else "l'area non contiene geometrie"
        )
    tipo, chiave, valori = presenti[0]
    valori = (
        [v[:2] for v in valori]
        if chiave == "points"
        else [[v[:2] for v in parte] for parte in valori]
    )
    geometria = json.dumps({chiave: valori, "spatialReference": SR})
    if len(geometria) > MAX_GEOMETRIA:
        raise ErroreUso("l'area è troppo dettagliata per il servizio: semplifica le geometrie")
    return {
        "geometry": geometria,
        "geometryType": tipo,
    }


def da_file(file, livello: str | None = None) -> dict:
    """Un file spaziale. Il GeoJSON è già in WGS 84 e lo leggiamo senza DuckDB."""
    if not Path(file).is_file():
        raise ErroreUso(f"file non trovato: {file}")
    if Path(file).suffix.lower() in (".geojson", ".json"):
        if livello is not None:
            raise ErroreUso("livello non vale per i file GeoJSON")
        return da_geojson(file)
    return da_geojson(spaziale.leggi(file, livello))


def _con_provincia(comuni: list[dict]) -> str:
    codici = {f["attributes"]["COD_PROV"] for f in comuni}
    province = interroga(
        PROVINCE,
        where=f"COD_PROV IN ({','.join(map(str, sorted(codici)))})",
        outFields="COD_PROV,SIGLA",
        returnGeometry="false",
    )["features"]
    sigle = {f["attributes"]["COD_PROV"]: f["attributes"]["SIGLA"] for f in province}
    voci = (
        f"{a['COMUNE']} ({sigle.get(a['COD_PROV'], '?')}) {a['PRO_COM_T']}"
        for a in (f["attributes"] for f in comuni)
    )
    return ", ".join(voci)


def _piatto(nome: str) -> str:
    """Senza accenti, apostrofi e maiuscole: Forlì, Forli' e forli diventano uguali."""
    lettere = unicodedata.normalize("NFD", nome.lower())
    return " ".join(re.sub(r"[^a-z ]", "", re.sub(r"[-/]", " ", lettere)).split())


def _simili(testo: str) -> list[dict]:
    """I comuni con il nome più vicino, tollerando accenti mancanti e refusi."""
    tutti, pagina = [], {"exceededTransferLimit": True}
    while pagina.get("exceededTransferLimit"):
        pagina = interroga(
            COMUNI,
            outFields="COMUNE,PRO_COM_T,COD_PROV",
            returnGeometry="false",
            orderByFields="PRO_COM_T",
            resultOffset=len(tutti),
        )
        tutti += pagina["features"]
    cercato = _piatto(testo)
    voti = []
    for f in tutti:
        nome = _piatto(f["attributes"]["COMUNE"])
        voto = SequenceMatcher(None, cercato, nome).ratio()
        if voto >= 0.75 or (len(cercato) > 2 and cercato in nome):
            voti.append((voto, f))
    return [f for _, f in sorted(voti, key=lambda v: -v[0])[:10]]


def da_comune(comune: str) -> dict:
    """Confini ISTAT 2026. Nome senza distinzione fra maiuscole e minuscole, o codice ISTAT."""
    testo = comune.strip()
    if not testo:
        raise ErroreUso("nome del comune vuoto")
    sicuro = testo.upper().replace("'", "''")
    if testo.isdigit():
        dove = f"PRO_COM_T='{testo.zfill(6)}'"
    else:
        dove = f"UPPER(COMUNE)='{sicuro}'"
    campi = {"outFields": "COMUNE,PRO_COM_T,COD_PROV", "outSR": 4326}
    trovati = interroga(COMUNI, where=dove, **campi)["features"]
    if len(trovati) > 1:
        trovati.sort(key=lambda f: f["attributes"]["PRO_COM_T"])
        raise ErroreUso(
            f"più comuni si chiamano {testo}: usa il codice ISTAT. {_con_provincia(trovati)}"
        )
    if not trovati:
        simili = [] if testo.isdigit() else _simili(testo)
        nomi = _con_provincia(simili) if simili else ""
        raise ErroreServizio(
            f"comune non trovato nei confini ISTAT 2026: {testo}"
            + (f". Nomi simili: {nomi}" if nomi else "")
        )
    return {
        "geometry": json.dumps({**trovati[0]["geometry"], "spatialReference": SR}),
        "geometryType": "esriGeometryPolygon",
    }
