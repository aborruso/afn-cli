"""Contro il servizio vero: uv run pytest -m rete. I conteggi sono del 27/12/2026."""

import json
import re
import shlex
from calendar import monthrange
from pathlib import Path

import pytest

import afn
from afn import cli, testi

pytestmark = pytest.mark.rete


def test_palermo_come_nel_calcolo_con_i_confini_istat():
    assert afn.conta(comune="Palermo").totale == 81
    assert afn.conta(comune="Palermo", con_anteprima=True).totale == 0


def test_paginazione_vera_senza_doppioni():
    r = afn.cerca(foglio="150")
    assert len({f.id for f in r}) == len(r) == r.totale > 2000


def test_enti_noti():
    assert {v.valore for v in afn.valori("ente")} == set(afn.ENTI)


def test_cli_e_libreria_uguali(capsys):
    cli.main(["cerca", "--punto", "13.3615,38.1157", "--buffer", "1000", "--json"])
    dati = json.loads(capsys.readouterr().out)
    r = afn.cerca(punto=(13.3615, 38.1157), buffer=1000)
    assert dati["foto"] == [f.dizionario() for f in r]


def test_fotoindici_del_foglio_249():
    da_foglio = afn.fotoindici(foglio="249")
    assert len(da_foglio) == 32
    assert afn.fotoindici(punto=(13.3615, 38.1157)) == da_foglio
    assert len(afn.fotoindici(foglio="133")) == 42


def test_foto_di_palermo_senza_anteprima(tmp_path):
    foto = afn.cerca(comune="Palermo", massimo=1)[0]
    with pytest.raises(afn.ErroreServizio, match=f"senza anteprima: {foto.id}"):
        afn.scarica_anteprime(foto.id, tmp_path)


@pytest.mark.parametrize(
    ("data", "dal", "al"),
    [
        ("1943", "1943-01-01", "1943-12-31"),
        ("1943-08", "1943-08-01", "1943-08-31"),
        ("1943-08-27", "1943-08-27", "1943-08-27"),
        (("1943-05-10", "1954-06"), "1943-05-10", "1954-06-30"),
    ],
)
def test_data_come_il_calcolo_in_python(data, dal, al):
    certe, forse = set(), set()
    for foto in afn.cerca(foglio="249"):
        testo = foto.data or "????-??-??"
        anno, mese, giorno = testo.split("-")
        if "?" in anno:
            forse.add(foto.id)
            continue
        m = (mese, mese) if "?" not in mese else ("01", "12")
        g = (giorno, giorno) if "?" not in giorno + mese else ("01", "31")
        ultimo = str(monthrange(int(anno), int(m[1]))[1])
        primo_giorno = f"{anno}-{m[0]}-{g[0]}"
        ultimo_giorno = f"{anno}-{m[1]}-{min(g[1], ultimo)}"
        if dal <= primo_giorno and ultimo_giorno <= al:
            certe.add(foto.id)
        elif primo_giorno <= al and ultimo_giorno >= dal:
            forse.add(foto.id)
    r = afn.cerca(foglio="249", data=data)
    assert {f.id for f in r} == certe
    assert r.senza_data_escluse == len(forse)


def test_filtri_della_ricerca_avanzata():
    """Conteggi del servizio interrogato a mano il 27/12/2026."""
    assert afn.conta(data="1943-08-27").totale == 367
    assert afn.conta(data="1943-08").totale == 6951
    assert afn.conta(volo="igm").totale == 10846
    assert afn.conta(focale=200.15).totale == 10
    assert afn.conta(focale=(200, 201)).totale == 5126
    assert afn.conta(scala=(1, 1_000_000)).totale == 165002 - 8790
    assert afn.conta(quota=(1, 100_000)).totale == 165002 - 133701


# Centralità mostrata dal WebGIS il 27/12/2026 per il punto 38.1157, 13.3615
CENTRALITA = {
    107621: 0.955,
    123856: 0.888,
    123884: 0.846,
    123883: 0.788,
    107627: 0.676,
    155346: 0.616,
    123889: 0.61,
    107626: 0.554,
    123911: 0.474,
    123937: 0.438,
    123888: 0.408,
    107622: 0.404,
    155345: 0.401,
    123946: 0.359,
    107628: 0.261,
    107620: 0.248,
    123857: 0.13,
    123892: 0.107,
    123928: 0.105,
    153953: 0.056,
    107604: 0.043,
    123930: 0.029,
    153954: 0.014,
}


def test_centralita_come_il_webgis():
    r = afn.cerca(punto=(13.3615, 38.1157), ordine="centralita")
    assert {f.id: f.centralita for f in r} == pytest.approx(CENTRALITA, abs=0.003)


def test_senza_misura_escluse():
    """Bologna: le 1.038 foto senza quota non devono sparire in silenzio."""
    tutte = afn.cerca(comune="Bologna", scala=(10_000, 20_000)).foto
    r = afn.conta(comune="Bologna", scala=(10_000, 20_000), quota=(1, 4999))
    assert r.totale == 0
    senza_scala = afn.valori("scala", comune="Bologna", quota=(1, 4999))
    assert not senza_scala
    ignote = afn.cerca(comune="Bologna").foto
    attese = [
        f
        for f in ignote
        if (f.scala is None or 10_000 <= f.scala <= 20_000)
        and (f.quota_m is None or f.quota_m <= 4999)
        and (f.scala is None or f.quota_m is None)
    ]
    assert r.senza_misura_escluse == len(attese) >= sum(f.quota_m is None for f in tutte) > 1000


def test_senza_data():
    assert afn.conta(senza_data=True).totale == 2809
    assert afn.conta(comune="Bologna", senza_data=True).totale == 1


ESEMPI = re.findall(
    r"^  (afn (?:cerca|valori) .*[^\]])$", testi.CERCA.split("ESEMPI")[1], re.MULTILINE
)
for _testo in (testi.VALORI, testi.ANTEPRIMA, testi.FOTOINDICI):
    ESEMPI += re.findall(r"^  (afn .*)$", _testo.split("ESEMPI\n")[1], re.MULTILINE)


README = (Path(__file__).parents[1] / "README.md").read_text()
ESEMPI += [e for e in re.findall(r"^(afn .*)$", README, re.MULTILINE) if e not in ESEMPI]


@pytest.fixture(scope="module")
def cartella(tmp_path_factory):
    """Una per tutti gli esempi: uno può usare il file scritto da quello prima."""
    return tmp_path_factory.mktemp("esempi")


@pytest.mark.parametrize("esempio", ESEMPI)
def test_esempi_dell_help(capsys, esempio, cartella, monkeypatch):
    monkeypatch.chdir(cartella)
    assert cli.main(shlex.split(esempio)[1:]) == 0
    assert capsys.readouterr().out.strip()
