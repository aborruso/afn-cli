import io
import json
import urllib.error
import urllib.parse

import pytest

from afn import servizio

RECORD = {
    "ftgm_4326_ftgm_id": 1,
    "ftgm_4326_voli_ente": "RAF",
    "ftgm_4326_voli_datx": "1943-08-?? 00:00:00.000",
    "ftgm_4326_voli_dyea": 1943,
    "ftgm_4326_stri_figm": "249",
    "ftgm_4326_stri_nust": "F-IS",
    "ftgm_4326_ftgm_nust": "7",
    "ftgm_4326_flat_ngtv_list": "295549, 62637",
    "ftgm_4326_stri_scla": 0,
    "ftgm_4326_stri_quta": 0,
    "ftgm_4326_stri_flen": 0,
    "ftgm_4326_stri_cmra": "",
    "ftgm_4326_stri_trip": "Zenitale",
    "ftgm_4326_voli_ttle": "Volo 1",
    "ftgm_4326_flat_supt_list": "",
    "ftgm_4326_flat_min": "http://afn.beniculturali.it/data/arcv_0052/4/2//abc_min.jpg",
}


JPG = b"\xff\xd8\xff finto"


def _documento(id_, serie, fogli, nome):
    cartella = {"sheets": fogli, "title": "TITOLO"}
    return {"id": id_, "path": f"IGM X/{nome}", "series": serie, "folder": cartella}


class Servizio:
    """Finto server ArcGIS: registra le richieste e simula conteggi e pagine."""

    def __init__(self):
        self.totale = 1
        self.comuni = []
        self.gruppi = []
        self.errore = None
        self.solo_senza_anteprima = False
        self.richieste = []
        self.scaricati = []
        self.http = None
        self.immagine = JPG
        self.fogli = []
        self.anteprime = {1: RECORD["ftgm_4326_flat_min"], 2: ""}
        self.fotoindici = [
            _documento("fi-a", "RAF", ["249"], "RAF_249_D'ORO_01.jpg"),
            _documento("fi-b", "VB", ["001"], "VB_1_01.jpg"),
            _documento("fi-c", "VB", ["133", "134"], "VB_133_01.jpg"),
        ]

    def __call__(self, richiesta, timeout):
        if richiesta.data is None:
            self.scaricati.append(richiesta.full_url)
            if richiesta.full_url.endswith("catalogo-fotoindici.json"):
                return io.BytesIO(json.dumps({"documents": self.fotoindici}).encode())
            if self.http:
                raise urllib.error.HTTPError(richiesta.full_url, self.http, "", {}, None)
            return io.BytesIO(self.immagine)
        p = dict(urllib.parse.parse_qsl(richiesta.data.decode()))
        self.richieste.append(p)
        if self.errore:
            corpo = {"error": {"code": 500, "message": self.errore}}
        elif "geoportale.istat.it" in richiesta.full_url:
            provincia = {"attributes": {"COD_PROV": 22, "SIGLA": "TN"}}
            corpo = {"features": [provincia] if "COD_PROV IN" in p["where"] else self.comuni}
        elif "serie100_IGM" in richiesta.full_url:
            corpo = {"features": [{"attributes": {"sheet": f}} for f in self.fogli]}
        elif "ftgm_id IN" in p["where"] and "flat_min" in p.get("outFields", "")[:50]:
            chiesti = p["where"].split("(")[1].rstrip(")").split(",")
            corpo = {
                "features": [
                    {"attributes": {"ftgm_4326_ftgm_id": i, "ftgm_4326_flat_min": u}}
                    for i, u in self.anteprime.items()
                    if str(i) in chiesti
                ]
            }
        elif "returnCountOnly" in p:
            corpo = {"count": 5 if "voli_dyea=0" in p["where"] else self.totale}
            if self.solo_senza_anteprima and "flat_min<>" in p["where"]:
                corpo = {"count": 0}
        elif "outStatistics" in p:
            corpo = {"features": self.gruppi}
        else:
            da, n = int(p["resultOffset"]), int(p["resultRecordCount"])
            quadrato = {"rings": [[[0, 0], [0, 1], [1, 1], [0, 0]]]}
            corpo = {
                "features": [
                    {
                        "attributes": RECORD | {"ftgm_4326_ftgm_id": i + 1},
                        **({"geometry": quadrato} if p["returnGeometry"] == "true" else {}),
                    }
                    for i in range(da, min(da + n, self.totale))
                ]
            }
        return io.BytesIO(json.dumps(corpo).encode())


@pytest.fixture
def server(monkeypatch, tmp_path_factory):
    finto = Servizio()
    monkeypatch.setattr(servizio.urllib.request, "urlopen", finto)
    monkeypatch.setattr(servizio.time, "sleep", lambda _: None)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path_factory.mktemp("cache")))
    return finto
