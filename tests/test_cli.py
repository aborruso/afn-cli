import csv
import io
import json
import subprocess
import sys

import duckdb
import pytest
from conftest import JPG

from afn import cli, testi

HELP = {
    (): testi.PRINCIPALE,
    ("cerca",): testi.CERCA,
    ("valori",): testi.VALORI,
    ("anteprima",): testi.ANTEPRIMA,
    ("fotoindici",): testi.FOTOINDICI,
}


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


@pytest.mark.parametrize("comando", ["cerca", "valori", "anteprima", "fotoindici"])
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
        (["cerca", "--ente", "VB", "--json", "--formato", "csv"], "usa solo uno dei due"),
        (["cerca", "--ente", "VB", "--conta", "--max", "3"], "si escludono"),
        (["cerca", "--ente", "VB", "--conta", "--formato", "csv"], "non vale"),
        (["cerca", "--file", "manca.gpkg"], "file non trovato"),
        (["cerca", "--file", __file__, "--comune", "Roma"], "una sola area"),
        (["cerca", "--livello", "x", "--ente", "VB"], "richiede un file"),
        (["cerca", "--ente", "VB", "--uscita", "x.shp"], "estensione non ammessa"),
        (["cerca", "--ente", "VB", "--uscita", "x.gpkg", "--conta"], "non si può usare"),
        (["cerca", "--ente", "VB", "--uscita", "x.gpkg", "--formato", "csv"], "non si può usare"),
        (["cerca", "--id", "1,x"], "numero intero"),
        (["cerca", "--id", ",".join(map(str, range(501)))], "da 1 a 500"),
        (["cerca", "--data", "1943-13"], "data non valida"),
        (["cerca", "--data", "1943-02-30"], "data non valida"),
        (["cerca", "--data", "27/08/1943"], "data non valida"),
        (["cerca", "--data", "1944..1943"], "deve precedere"),
        (["cerca", "--data", "1943..1944..1945"], "A..B"),
        (["cerca", "--data", "1943", "--anni", "1943"], "si escludono"),
        (["cerca", "--volo", "%"], "non ammesso"),
        (["cerca", "--senza-data", "--anni", "1943"], "si escludono"),
        (["cerca", "--ente", "VB", "--ordine", "centralita"], "richiede un punto"),
        (["cerca", "--punto", "13,38", "--buffer", "9", "--ordine", "centralita"], "senza buffer"),
        (["cerca", "--punto", "13,38", "--ordine", "data", "--conta"], "si escludono"),
        (["cerca", "--scala", "1:35000"], "numero o un intervallo"),
        (["cerca", "--scala", "0"], "maggiori di 0"),
        (["cerca", "--quota", "3000-1000"], "in ordine"),
        (["valori"], "manca: campo"),
        (["valori", "macchina"], "valore non ammesso"),
        (["anteprima"], "manca: id"),
        (["anteprima", "abc"], "numero intero"),
        (["anteprima", *map(str, range(51))], "da 1 a 50"),
        (["anteprima", "1", "--cartella", __file__], "non è una cartella"),
        (["fotoindici"], "uno e uno solo"),
        (["fotoindici", "--foglio", "249", "--punto", "13,38"], "non si può usare insieme"),
        (["fotoindici", "--foglio", "0"], "foglio non valido"),
        (["fotoindici", "--id", "fi-a,"], "id vuoto"),
        (["fotoindici", "--foglio", "249", "--cartella", "x"], "richiede --scarica"),
        (["fotoindici", "--foglio", "249", "--miniature"], "richiede --scarica"),
        (["fotoindici", "--foglio", "249", "--scarica", "--cartella", __file__], "non è una"),
    ],
)
def test_uso_non_valido(server, capsys, argomenti, messaggio):
    codice, out, err = esegui(capsys, *argomenti)
    assert (codice, out) == (2, "")
    assert err.startswith("afn: uso non valido: ") and messaggio in err
    assert not server.richieste and not server.scaricati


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


def test_anteprima(server, capsys, tmp_path):
    comando = ("anteprima", "1", "--cartella", str(tmp_path / "nuova"), "--json")
    codice, out, err = esegui(capsys, *comando)
    file = tmp_path / "nuova" / "afn_1.jpg"
    atteso = {"id": 1, "percorso": str(file), "byte": len(JPG), "gia_presente": False}
    assert (codice, json.loads(out), err) == (0, [atteso], "")
    assert file.read_bytes() == JPG
    assert json.loads(esegui(capsys, *comando)[1]) == [atteso | {"gia_presente": True}]
    assert len(server.scaricati) == 1


def test_anteprima_mancante_non_scarica_niente(server, capsys, tmp_path):
    codice, out, err = esegui(capsys, "anteprima", "1", "2", "9", "--cartella", str(tmp_path))
    assert (codice, out) == (1, "")
    assert "id inesistenti: 9; foto senza anteprima: 2" in err
    assert not server.scaricati and not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("http", "immagine", "messaggio"),
    [(404, JPG, "HTTP 404"), (None, b"<html>", "non è un JPG")],
)
def test_scarico_fallito_non_lascia_file(server, capsys, tmp_path, http, immagine, messaggio):
    server.http, server.immagine = http, immagine
    codice, out, err = esegui(capsys, "anteprima", "1", "--cartella", str(tmp_path))
    assert (codice, out) == (1, "") and messaggio in err
    assert len(server.scaricati) == 1 and not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("foglio", "attesi"),
    [
        ("249", ["fi-a"]),
        ("1", ["fi-b"]),
        ("001", ["fi-b"]),
        ("133", ["fi-c"]),
        ("133-134", ["fi-c"]),
    ],
)
def test_fotoindici_per_foglio(server, capsys, foglio, attesi):
    codice, out, _ = esegui(capsys, "fotoindici", "--foglio", foglio, "--json")
    assert (codice, [f["id"] for f in json.loads(out)]) == (0, attesi)


def test_fotoindici_dal_punto_e_nessun_risultato(server, capsys):
    server.fogli = ["133-134"]
    assert esegui(capsys, "fotoindici", "--punto", "13,42")[1].startswith("fi-c\tVB\t133-134\t")
    server.fogli = []
    codice, out, err = esegui(capsys, "fotoindici", "--punto", "38,13", "--json")
    assert (codice, json.loads(out)) == (0, []) and "invertite" in err
    _, out, err = esegui(capsys, "fotoindici", "--foglio", "999")
    assert out == "nessun fotoindice trovato\n" and "999" in err


def test_fotoindici_scarica(server, capsys, tmp_path):
    comando = ("fotoindici", "--id", "fi-a", "--scarica", "--cartella", str(tmp_path), "--json")
    codice, out, err = esegui(capsys, *comando)
    voce = json.loads(out)[0]
    assert codice == 0 and "1/1" in err and "scaricato" in err
    assert voce["percorso"] == str(tmp_path / "RAF_249_D'ORO_01.jpg")
    assert server.scaricati[-1].endswith("/IGM%20X/RAF_249_D%27ORO_01.jpg")
    assert all(campo in testi.FOTOINDICI for campo in voce)
    assert "già presente" in esegui(capsys, *comando)[2]
    voce = json.loads(esegui(capsys, *comando, "--miniature")[1])[0]
    assert voce["percorso"].endswith("/RAF_249_D'ORO_01_miniatura.jpg")
    assert "/fotoindici-miniature/IGM%20X/" in server.scaricati[-1]
    codice, out, err = esegui(capsys, "fotoindici", "--id", "fi-z")
    assert (codice, out) == (1, "") and "fi-z" in err


def test_uscita_non_sovrascrive_e_non_scrive_file_vuoti(server, capsys, tmp_path):
    file = tmp_path / "foto.gpkg"
    server.totale = 0
    codice, out, _ = esegui(capsys, "cerca", "--ente", "VB", "--uscita", str(file), "--json")
    assert (codice, json.loads(out)["percorso"]) == (0, None) and not file.exists()
    file.write_text("mio")
    server.richieste.clear()
    codice, out, err = esegui(capsys, "cerca", "--ente", "VB", "--uscita", str(file))
    assert (codice, out) == (2, "") and "esiste già" in err
    assert file.read_text() == "mio" and not server.richieste


def test_estensione_spatial_non_scaricabile(server, capsys, tmp_path, monkeypatch):
    class Finta:
        def execute(self, _):
            raise duckdb.IOException("Failed to download extension")

    monkeypatch.setattr(duckdb, "connect", Finta)
    file = tmp_path / "area.gpkg"
    file.touch()
    codice, out, err = esegui(capsys, "cerca", "--file", str(file))
    assert (codice, out) == (1, "") and "extensions.duckdb.org" in err


def test_duckdb_si_carica_solo_quando_serve():
    codice = "import sys, afn.cli; sys.exit('duckdb' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", codice], check=False).returncode == 0


def test_efoto_per_id(server, capsys):
    codice, out, err = esegui(capsys, "cerca", "--id", "1,2,2", "--formato", "efoto")
    assert codice == 0 and out.startswith("1.\nEnte produttore: RAF | Data del volo: agosto 1943 |")
    assert "ftgm_id IN (1,2)" in server.richieste[0]["where"]
    assert "1 id su 2 inesistenti" in err
    server.totale = 0
    assert (
        esegui(capsys, "cerca", "--ente", "VB", "--formato", "efoto")[1] == "nessuna foto trovata\n"
    )


def test_dichiara_le_foto_senza_misura(server, capsys):
    codice, out, err = esegui(capsys, "cerca", "--quota", "1-4999", "--conta", "--json")
    assert (codice, json.loads(out)["senza_misura_escluse"]) == (0, 1)
    assert "escluse 1 foto di cui il catalogo non ha scala, quota o focale" in err
