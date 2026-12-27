"""Contro il servizio vero: uv run pytest -m rete. I conteggi sono del 27/12/2026."""

import json
import re
import shlex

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


ESEMPI = re.findall(
    r"^  (afn (?:cerca|valori) .*[^\]])$", testi.CERCA.split("ESEMPI")[1], re.MULTILINE
)
for _testo in (testi.VALORI, testi.ANTEPRIMA, testi.FOTOINDICI):
    ESEMPI += re.findall(r"^  (afn .*)$", _testo.split("ESEMPI\n")[1], re.MULTILINE)


@pytest.fixture(scope="module")
def cartella(tmp_path_factory):
    """Una per tutti gli esempi: uno può usare il file scritto da quello prima."""
    return tmp_path_factory.mktemp("esempi")


@pytest.mark.parametrize("esempio", ESEMPI)
def test_esempi_dell_help(capsys, esempio, cartella, monkeypatch):
    monkeypatch.chdir(cartella)
    assert cli.main(shlex.split(esempio)[1:]) == 0
    assert capsys.readouterr().out.strip()
