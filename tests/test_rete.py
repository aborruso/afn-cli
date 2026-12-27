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


ESEMPI = re.findall(
    r"^  (afn (?:cerca|valori) .*[^\]])$", testi.CERCA.split("ESEMPI")[1], re.MULTILINE
)
ESEMPI += re.findall(r"^  (afn valori .*)$", testi.VALORI.split("ESEMPI")[1], re.MULTILINE)


@pytest.mark.parametrize("esempio", ESEMPI)
def test_esempi_dell_help(capsys, esempio):
    assert cli.main(shlex.split(esempio)[1:]) == 0
    assert capsys.readouterr().out.strip()
