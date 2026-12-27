import csv
import io
import json

import pytest

from afn import cli, testi

HELP = {(): testi.PRINCIPALE, ("cerca",): testi.CERCA, ("valori",): testi.VALORI}


def esegui(capsys, *argomenti):
    codice = cli.main(list(argomenti))
    return codice, *capsys.readouterr()


@pytest.mark.parametrize("comando", HELP)
@pytest.mark.parametrize("opzione", ["-h", "--help"])
def test_help(capsys, comando, opzione):
    with pytest.raises(SystemExit) as uscita:
        cli.main([*comando, opzione])
    out, err = capsys.readouterr()
    assert (uscita.value.code, out, err) == (0, HELP[comando], "")
    assert all(f"\n  {n}  " in out for n in (0, 1, 2))


@pytest.mark.parametrize("comando", ["cerca", "valori"])
def test_help_descrive_ogni_opzione(comando):
    sotto = cli._parser()._subparsers._group_actions[0].choices[comando]
    for azione in sotto._actions:
        for opzione in azione.option_strings:
            assert opzione in HELP[(comando,)]


def test_help_descrive_ogni_campo():
    for campo in cli.Foto.__dataclass_fields__:
        assert campo == "geometria" or campo in testi.CERCA


@pytest.mark.parametrize(
    ("argomenti", "messaggio"),
    [
        ([], "manca il comando"),
        (["boh"], "valore non ammesso"),
        (["cerca"], "almeno un'area o un filtro"),
        (["cerca", "--boh"], "argomenti sconosciuti: --boh"),
        (["cerca", "--ente"], "--ente: manca il valore"),
        (["cerca", "--ente", "VB", "--ente", "AM"], "più volte"),
        (["cerca", "--punto", "13"], "serve LON,LAT"),
        (["cerca", "--anni", "abc"], "anno o un intervallo"),
        (["cerca", "--max", "-1"], "--max"),
        (["cerca", "--con-anteprima", "--senza-anteprima"], "non si può usare insieme"),
        (["cerca", "--ente", "VB", "--json", "--formato", "csv"], "si escludono"),
        (["cerca", "--ente", "VB", "--conta", "--max", "3"], "si escludono"),
        (["cerca", "--ente", "VB", "--conta", "--formato", "csv"], "non vale"),
        (["valori"], "manca: campo"),
        (["valori", "scala"], "valore non ammesso"),
    ],
)
def test_uso_non_valido(server, capsys, argomenti, messaggio):
    codice, out, err = esegui(capsys, *argomenti)
    assert (codice, out) == (2, "")
    assert err.startswith("afn: uso non valido: ") and messaggio in err
    assert not server.richieste


def test_errore_del_servizio(server, capsys):
    server.errore = "guasto"
    codice, out, err = esegui(capsys, "cerca", "--ente", "VB", "--json")
    assert (codice, out) == (1, "")
    assert err.startswith("afn: errore: ")


def test_json_e_avviso_di_taglio(server, capsys):
    server.totale = 150
    codice, out, err = esegui(capsys, "cerca", "--anni", "1943", "--json")
    dati = json.loads(out)
    assert codice == 0
    assert (dati["totale"], dati["restituite"], dati["senza_data_escluse"]) == (150, 100, 5)
    assert "100 foto su 150" in err and "5 foto senza data" in err


@pytest.mark.parametrize("formato", ["json", "geojson", "csv", "testo"])
def test_nessun_risultato(server, capsys, formato):
    server.totale = 0
    codice, out, err = esegui(capsys, "cerca", "--ente", "VB", "--formato", formato)
    assert codice == 0 and "parziale" in err
    if formato == "json":
        assert json.loads(out)["foto"] == []
    elif formato == "geojson":
        assert json.loads(out)["features"] == []
    elif formato == "csv":
        assert len(out.splitlines()) == 1
    else:
        assert out == "nessuna foto trovata\n"


def test_csv_e_geojson(server, capsys):
    _, out, _ = esegui(capsys, "cerca", "--ente", "VB", "--formato", "csv")
    riga = next(csv.DictReader(io.StringIO(out)))
    assert (riga["negativi"], riga["scala"]) == ("295549; 62637", "")
    _, out, _ = esegui(capsys, "cerca", "--ente", "VB", "--formato", "geojson")
    assert json.loads(out)["features"][0]["geometry"]["type"] == "Polygon"


def test_valori(server, capsys):
    server.gruppi = [{"attributes": {"ftgm_4326_voli_dyea": a, "n": 3}} for a in (0, 1943)]
    assert esegui(capsys, "valori", "anno")[1] == "-\t3\n1943\t3\n"
    dati = json.loads(esegui(capsys, "valori", "anno", "--json")[1])
    assert dati == [{"valore": None, "foto": 3}, {"valore": 1943, "foto": 3}]


def test_zero_per_colpa_del_filtro_anteprima(server, capsys):
    server.totale, server.solo_senza_anteprima = 81, True
    codice, out, err = esegui(capsys, "cerca", "--ente", "VB", "--con-anteprima", "--conta")
    assert (codice, out) == (0, "0\n")
    assert "le foto sono 81" in err and "parziale" not in err


def test_valori_dichiara_le_foto_senza_data(server, capsys):
    server.gruppi = [{"attributes": {"ftgm_4326_voli_ente": "RAF", "n": 3}}]
    _, _, err = esegui(capsys, "valori", "ente", "--anni", "1943")
    assert "5 foto senza data" in err
