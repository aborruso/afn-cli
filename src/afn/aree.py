"""Aree di ricerca: da punto, riquadro, GeoJSON o comune ai parametri ArcGIS."""

import json
import re
from itertools import pairwise
from pathlib import Path

from .errori import ErroreServizio, ErroreUso
from .servizio import COMUNI, PROVINCE, interroga

SR = {"wkid": 4326}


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
    punti, linee, anelli = [], [], []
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
                    anelli += _anelli(c)
                case "MultiPolygon":
                    anelli += [a for p in c for a in _anelli(p)]
                case altro:
                    raise ErroreUso(f"tipo di geometria non ammesso nel GeoJSON: {altro}")
        for lon, lat, *_ in [*punti, *(v for parte in linee + anelli for v in parte)]:
            _controlla(lon, lat)
    except (KeyError, TypeError, ValueError, IndexError, AttributeError) as e:
        raise ErroreUso("GeoJSON non valido o senza geometrie leggibili") from e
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
        raise ErroreUso("il GeoJSON deve contenere solo punti, solo linee o solo poligoni")
    tipo, chiave, valori = presenti[0]
    valori = (
        [v[:2] for v in valori]
        if chiave == "points"
        else [[v[:2] for v in parte] for parte in valori]
    )
    return {
        "geometry": json.dumps({chiave: valori, "spatialReference": SR}),
        "geometryType": tipo,
    }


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
    return ", ".join(sorted(voci))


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
        raise ErroreUso(
            f"più comuni si chiamano {testo}: usa il codice ISTAT. {_con_provincia(trovati)}"
        )
    if not trovati:
        simili = []
        if not testo.isdigit():
            simili = interroga(
                COMUNI,
                where=f"UPPER(COMUNE) LIKE '%{re.sub("[AEIOU]''$", '_', sicuro)}%'",
                returnGeometry="false",
                **campi,
            )["features"]
        nomi = _con_provincia(simili[:10]) if simili else ""
        raise ErroreServizio(
            f"comune non trovato nei confini ISTAT 2026: {testo}"
            + (f". Nomi simili: {nomi}" if nomi else "")
        )
    return {
        "geometry": json.dumps({**trovati[0]["geometry"], "spatialReference": SR}),
        "geometryType": "esriGeometryPolygon",
    }
