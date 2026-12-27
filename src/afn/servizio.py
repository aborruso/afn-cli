"""Chiamate ai servizi di ICCD e ISTAT."""

import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from .errori import ErroreServizio
from .turno import turno

FOTOGRAMMI = (
    "https://iccd-geodati.cultura.gov.it/server/rest/services/Hosted/ftgm_4326/FeatureServer/0"
)
COMUNI = "https://geoportale.istat.it/server/rest/services/LimAmm/LimitiAmministrativi/MapServer/61"
PROVINCE = (
    "https://geoportale.istat.it/server/rest/services/LimAmm/LimitiAmministrativi/MapServer/60"
)
TENTATIVI = 3
TIMEOUT = 60


def _chiama(url: str, corpo: bytes | None, leggi):
    host = urllib.parse.urlsplit(url).hostname
    for tentativo in range(1, TENTATIVI + 1):
        richiesta = urllib.request.Request(url, corpo, {"User-Agent": "afn-cli"})
        try:
            with turno(), urllib.request.urlopen(richiesta, timeout=TIMEOUT) as risposta:
                return leggi(risposta)
        except urllib.error.HTTPError as e:
            if e.code < 500 or tentativo == TENTATIVI:
                raise ErroreServizio(f"{host} risponde HTTP {e.code} per {url}") from e
        except (OSError, ValueError, http.client.HTTPException) as e:
            if tentativo == TENTATIVI:
                raise ErroreServizio(f"{host} non raggiungibile o risposta non valida: {e}") from e
        time.sleep(tentativo)


def scarica(url: str) -> bytes:
    return _chiama(url, None, lambda risposta: risposta.read())


def interroga(livello: str, **parametri) -> dict:
    """Esegue una query in POST: i poligoni possono non stare in un URL."""
    corpo = urllib.parse.urlencode({"f": "json", "where": "1=1", **parametri}).encode()
    dati = _chiama(f"{livello}/query", corpo, json.load)
    host = urllib.parse.urlsplit(livello).hostname
    # ArcGIS segnala gli errori nel corpo, con HTTP 200
    if "error" in dati:
        raise ErroreServizio(f"{host} segnala: {dati['error'].get('message') or dati['error']}")
    return dati
