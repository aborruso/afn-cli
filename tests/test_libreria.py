import json
from pathlib import Path

import pytest

import afn
from afn.centralita import centralita


def test_foto_normalizzata(server):
    foto = afn.cerca(ente="raf")[0]
    assert foto.data == "1943-08-??"
    assert foto.negativi == ["295549", "62637"]
    assert (foto.scala, foto.quota_m, foto.focale_mm, foto.macchina) == (None,) * 4
    assert foto.anteprima == (
        "https://iccd-geodati.cultura.gov.it/afn-webgis/img/thumbs/arcv_0052/4/2/abc_min.jpg"
    )


def test_paginazione_completa(server):
    server.totale = 4500
    r = afn.cerca(ente="RAF")
    assert [f.id for f in r] == list(range(1, 4501))
    assert not r.troncato


def test_massimo_dichiara_il_taglio(server):
    server.totale = 4500
    r = afn.cerca(ente="RAF", massimo=10)
    assert (len(r), r.totale, r.troncato) == (10, 4500, True)


def test_errore_nel_corpo_con_http_200(server):
    server.errore = "campo inesistente"
    with pytest.raises(afn.ErroreServizio, match="campo inesistente"):
        afn.cerca(ente="RAF")


def test_rete_assente_riprova_e_poi_errore(server, monkeypatch):
    prove = []

    def giu(*_, **__):
        prove.append(1)
        raise TimeoutError("tempo scaduto")

    monkeypatch.setattr(afn.servizio.urllib.request, "urlopen", giu)
    with pytest.raises(afn.ErroreServizio, match="non raggiungibile"):
        afn.conta(ente="RAF")
    assert len(prove) == 3


def test_apici_nei_filtri(server):
    afn.conta(strisciata="1' OR '1'='1")
    assert server.richieste[0]["where"].endswith("='1'' OR ''1''=''1'")


def test_foglio_doppio_e_zeri(server):
    afn.conta(foglio="0133")
    dove = server.richieste[0]["where"]
    assert "='133'" in dove and "LIKE '133-%'" in dove and "LIKE '%-133'" in dove


def test_anni_contano_le_foto_senza_data(server):
    assert afn.conta(anni=(1943, 1945)).senza_data_escluse == 5


def test_geojson_orienta_gli_anelli(server):
    antiorario = [[13, 38], [14, 38], [14, 39], [13, 39], [13, 38]]
    afn.conta(geojson={"type": "Polygon", "coordinates": [antiorario]})
    assert json.loads(server.richieste[0]["geometry"])["rings"] == [antiorario[::-1]]


@pytest.mark.parametrize(
    "filtri",
    [
        {},
        {"punto": (13, 38), "comune": "Palermo"},
        {"buffer": 100},
        {"punto": (13, 38), "buffer": 0},
        {"punto": (200, 38)},
        {"riquadro": (14, 38, 13, 39)},
        {"geojson": "non-esiste.geojson"},
        {"geojson": {"type": "FeatureCollection", "features": []}},
        {"geojson": {"type": "Polygon"}},
        {"ente": "RAFF"},
        {"ente": ""},
        {"foglio": "0"},
        {"foglio": "%"},
        {"anni": (1950, 1940)},
    ],
)
def test_uso_non_valido_prima_della_rete(server, filtri):
    with pytest.raises(afn.ErroreUso):
        afn.cerca(**filtri)
    assert not server.richieste


def _comune(nome, codice):
    dati = {"COMUNE": nome, "PRO_COM_T": codice, "COD_PROV": int(codice[:3])}
    return {"attributes": dati, "geometry": {"rings": []}}


def test_comune_ambiguo_elenca_i_codici(server):
    server.comuni = [_comune("Samone", "022165"), _comune("Samone", "001235")]
    with pytest.raises(afn.ErroreUso, match=r"Samone \(\?\) 001235, Samone \(TN\) 022165"):
        afn.conta(comune="Samone")


def test_comune_inesistente(server):
    with pytest.raises(afn.ErroreServizio, match="non trovato"):
        afn.conta(comune="Paperopoli")


@pytest.mark.parametrize(
    ("scritto", "primo"),
    [("Forli", "Forlì"), ("Palermi", "Palermo"), ("Reggio Emilia", "Reggio nell'Emilia")],
)
def test_nomi_simili(monkeypatch, scritto, primo):
    nomi = ["Forlimpopoli", "Forlì", "Palermo", "Reggio nell'Emilia", "Roma"]
    comuni = [{"attributes": {"COMUNE": n, "PRO_COM_T": "1", "COD_PROV": 1}} for n in nomi]
    monkeypatch.setattr(afn.aree, "interroga", lambda *_, **__: {"features": comuni})
    assert afn.aree._simili(scritto)[0]["attributes"]["COMUNE"] == primo


def test_efoto_uguale_al_webgis():
    """L'atteso è il testo di «Copia elenco» nel WebGIS, copiato il 27/12/2026 per le stesse foto."""
    qui = Path(__file__).parent
    righe = json.loads((qui / "efoto_righe.json").read_text())
    atteso = (qui / "efoto_atteso.txt").read_text()
    assert afn.testo_efoto(afn.catalogo._foto(r, None) for r in righe) == atteso


def test_centralita_su_un_quadrato():
    # All'equatore un quadrato piccolo resta un quadrato
    quadrato = {"coordinates": [[[0, 0], [0, 0.1], [0.1, 0.1], [0.1, 0], [0, 0]]]}
    valori = [centralita((x, 0.05), quadrato) for x in (0.05, 0.025, 0, 0.2)]
    assert valori == pytest.approx([1, 0.5, 0, 0], abs=0.003)


def test_ordine_per_centralita(server):
    server.totale = 3
    r = afn.cerca(punto=(0.3, 0.6), ordine="centralita", massimo=2)
    assert (len(r), r.totale) == (2, 3) and 0 < r[0].centralita <= 1
    assert r[0].geometria is None
