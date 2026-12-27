import io
import json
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


class Servizio:
    """Finto server ArcGIS: registra le richieste e simula conteggi e pagine."""

    def __init__(self):
        self.totale = 1
        self.comuni = []
        self.gruppi = []
        self.errore = None
        self.solo_senza_anteprima = False
        self.richieste = []

    def __call__(self, richiesta, timeout):
        p = dict(urllib.parse.parse_qsl(richiesta.data.decode()))
        self.richieste.append(p)
        if self.errore:
            corpo = {"error": {"code": 500, "message": self.errore}}
        elif "geoportale.istat.it" in richiesta.full_url:
            provincia = {"attributes": {"COD_PROV": 22, "SIGLA": "TN"}}
            corpo = {"features": [provincia] if "COD_PROV IN" in p["where"] else self.comuni}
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
def server(monkeypatch, request):
    finto = Servizio()
    monkeypatch.setattr(servizio.urllib.request, "urlopen", finto)
    monkeypatch.setattr(servizio.time, "sleep", lambda _: None)
    return finto
