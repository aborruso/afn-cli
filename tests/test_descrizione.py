"""L'help in JSON: deve dire le stesse cose dell'help testuale e della CLI."""

import itertools
import json

import pytest

from afn import catalogo, cli, immagini, testi
from afn.cli import Foto

HELP = {
    "cerca": testi.CERCA,
    "valori": testi.VALORI,
    "anteprima": testi.ANTEPRIMA,
    "fotoindici": testi.FOTOINDICI,
}


def aiuto(capsys, *argomenti):
    with pytest.raises(SystemExit) as uscita:
        cli.main(list(argomenti))
    out, err = capsys.readouterr()
    assert (uscita.value.code, err) == (0, "")
    return json.loads(out)


def descrizione(capsys, comando):
    return aiuto(capsys, comando, "--help", "--json")


@pytest.mark.parametrize("comando", [[], *([c] for c in HELP)])
def test_ordine_delle_opzioni_indifferente(capsys, comando):
    atteso = aiuto(capsys, *comando, "--help", "--json")
    assert aiuto(capsys, *comando, "--json", "--help") == atteso
    assert aiuto(capsys, *comando, "-h", "--json") == atteso
    assert aiuto(capsys, "--json", *comando, "--help") == atteso
    assert atteso["nome"] == (comando or ["afn"])[0]


@pytest.mark.parametrize("argomenti", [["nosuch", "--help", "--json"], ["--json", "cerca"]])
def test_uso_non_valido(capsys, argomenti):
    assert cli.main(argomenti) == 2
    out, err = capsys.readouterr()
    assert out == "" and err.startswith("afn: uso non valido: ")


def test_indice(capsys):
    d = aiuto(capsys, "--help", "--json")
    assert [c["nome"] for c in d["comandi"]] == list(cli.COMANDI)
    assert "afn cerca --help --json" in testi.PRINCIPALE
    # --json sul comando principale vale solo con --help, quindi non è nel parser
    del_parser = {o for a in cli._parser()._actions for o in a.option_strings}
    assert {n for o in d["opzioni_globali"] for n in o["nomi"]} == del_parser | {"--json"}


@pytest.mark.parametrize("comando", HELP)
def test_argomenti_del_parser(capsys, comando):
    d = descrizione(capsys, comando)
    azioni = cli._parser()._subparsers._group_actions[0].choices[comando]._actions
    assert [o["nomi"] for o in d["opzioni"]] == [
        a.option_strings for a in azioni if a.option_strings
    ]
    assert [a["nome"] for a in d["argomenti"]] == [a.dest for a in azioni if not a.option_strings]
    noti = {n for o in d["opzioni"] for n in o["nomi"]}
    v = d["vincoli"]
    nominate = {o for g in v["esclusivi"] for o in g["opzioni"]} | {
        o for g in v["almeno_una"] for o in g
    }
    nominate |= {o for r in v["richiede"] for o in [r["opzione"], *r["almeno_una"]]}
    nominate |= {o for i in v["incompatibili"] for o in (i["opzione"], i["con"])}
    assert nominate <= noti


def test_campi(capsys):
    json_cerca = next(f for f in descrizione(capsys, "cerca")["formati"] if f["nome"] == "json")
    foto = [c["nome"] for c in json_cerca["campi"][-1]["campi"]]
    assert foto == [c for c in Foto.__dataclass_fields__ if c != "geometria"]
    json_indici = next(
        f for f in descrizione(capsys, "fotoindici")["formati"] if f["nome"] == "json"
    )
    attesi = [*immagini.Fotoindice.__dataclass_fields__, *immagini.Scaricato.__dataclass_fields__]
    assert [c["nome"] for c in json_indici["campi"]] == list(dict.fromkeys(attesi))


# Scritti per il JSON: riassumono, non citano
_PROPRI = {"errore di esecuzione", "uso non valido: correggere, non riprovare"}
_CITATI = {
    "descrizione",
    "significato",
    "limiti",
    "avvertenze",
    "esempi",
    "da_riprovare",
    "da_correggere",
    "senza_risultati",
}


def citazioni(x, chiave=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from citazioni(v, k)
    elif isinstance(x, list):
        for v in x:
            yield from citazioni(v, chiave)
    elif chiave in _CITATI and x not in _PROPRI:
        yield x


@pytest.mark.parametrize("comando", [None, *HELP])
def test_testi_uguali_all_help(capsys, comando):
    d = aiuto(capsys, *([comando] if comando else []), "--help", "--json")
    testo = " ".join(HELP.get(comando, testi.PRINCIPALE).split())
    for voce in citazioni(d):
        # Il JSON aggiunge un punto che nell'help testuale manca, a fine riga
        for togli in (". Questi", ". Richiede"):
            if voce not in testo:
                voce = voce.replace(togli, togli[1:])
        assert voce in testo


VALORI = {
    "--punto": "13.36,38.11",
    "--riquadro": "13.33,38.10,13.39,38.14",
    "--comune": "Palermo",
    "--buffer": "10",
    "--livello": "x",
    "--anni": "1943",
    "--data": "1943",
    "--max": "3",
    "--ordine": "data",
    "--formato": "json",
    "--foglio": "249",
    "--id": "fi-1",
    "--cartella": ".",
}
BASE = {"cerca": ["--ente", "VB"], "valori": ["anno"], "fotoindici": []}


class Rete(Exception):
    pass


@pytest.fixture
def codice(monkeypatch, tmp_path, capsys):
    """Il codice di uscita, oppure "rete" se gli argomenti sono validi."""

    def niente(*_, **__):
        raise Rete

    monkeypatch.setattr("urllib.request.urlopen", niente)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    area = tmp_path / "area.geojson"
    area.write_text('{"type":"Point","coordinates":[13.36,38.11]}')
    valori = VALORI | {"--file": str(area), "--uscita": str(tmp_path / "x.gpkg")}

    def esegui(comando, *opzioni):
        argomenti = [comando, *BASE[comando]]
        for o in opzioni:
            nome, valore = o if isinstance(o, tuple) else (o, valori.get(o))
            argomenti += [nome] if valore is None else [nome, valore]
        try:
            return cli.main(argomenti)
        except Rete:
            return "rete"
        finally:
            capsys.readouterr()

    return esegui


@pytest.mark.parametrize("comando", BASE)
def test_combinazioni_vietate(capsys, codice, comando):
    v = descrizione(capsys, comando)["vincoli"]
    for gruppo in v["esclusivi"]:
        for coppia in itertools.combinations(gruppo["opzioni"], 2):
            assert codice(comando, *coppia) == 2, coppia
        if gruppo["obbligatorio"]:
            assert codice(comando) == 2
    # Il resto del comando è valido, così l'uscita 2 dipende solo dal vincolo
    valido = ["--foglio"] if comando == "fotoindici" else []
    for r in v["richiede"]:
        for valore in r.get("valori", [VALORI.get(r["opzione"])]):
            assert codice(comando, *valido, (r["opzione"], valore)) == 2, r
    for i in v["incompatibili"]:
        if "estensioni" in i:
            continue  # test_livello_secondo_l_estensione
        punto = ["--punto"] if i["con"] == "--buffer" else []
        for valore in i["valori"]:
            assert codice(comando, *punto, (i["opzione"], valore), i["con"]) == 2, i


@pytest.mark.parametrize(
    ("comando", "opzioni"),
    [
        ("cerca", ["--json", ("--formato", "json")]),
        ("cerca", ["--conta", ("--formato", "json")]),
        ("cerca", ["--conta", ("--formato", "testo")]),
        ("cerca", ["--uscita", "--json"]),
        ("cerca", ["--punto", ("--ordine", "centralita")]),
        ("cerca", ["--punto", "--buffer"]),
        ("cerca", ["--file", "--buffer"]),
        ("valori", []),
        ("valori", ["--punto", "--buffer"]),
        ("fotoindici", ["--foglio"]),
        ("fotoindici", ["--id", "--scarica", "--miniature", "--cartella"]),
    ],
)
def test_combinazioni_ammesse(codice, comando, opzioni):
    assert codice(comando, *opzioni) == "rete"


def test_cerca_vuole_almeno_un_filtro(capsys):
    [filtri] = descrizione(capsys, "cerca")["vincoli"]["almeno_una"]
    assert cli.main(["cerca"]) == 2
    capsys.readouterr()
    # Tutto ciò che anche valori accetta, tranne quello che non basta da solo
    comuni = {n for o in descrizione(capsys, "valori")["opzioni"] for n in o["nomi"]}
    assert set(filtri) == comuni - {"--buffer", "--livello", "--json", "-h", "--help"}


def test_numeri(capsys):
    cerca = {o["nomi"][-1]: o for o in descrizione(capsys, "cerca")["opzioni"]}
    for opzione, chiave in (("buffer", "punto"), ("anni", None)):
        for estremo, fuori in (("minimo", -1), ("massimo", 1)):
            valore = cerca[f"--{opzione}"][estremo]
            altro = {"punto": (13.36, 38.11)} if chiave else {}
            catalogo._ricerca(**{opzione: valore}, **altro)
            with pytest.raises(catalogo.ErroreUso):
                catalogo._ricerca(**{opzione: valore + fuori}, **altro)


def test_opzioni_non_ripetibili(capsys, codice):
    for opzione in descrizione(capsys, "cerca")["opzioni"]:
        nome = opzione["nomi"][-1]
        if "ripetibile" in opzione:
            assert codice("cerca", (nome, "1"), (nome, "1")) == 2, nome


def test_ente_senza_badare_alle_maiuscole(codice):
    assert codice("cerca", ("--anni", "1943"), "--conta") == "rete"
    assert codice("valori", ("--ente", "raf")) == "rete"
    assert codice("valori", ("--ente", "boh")) == 2


@pytest.mark.parametrize("comando", ["cerca", "valori"])
def test_livello_secondo_l_estensione(capsys, codice, tmp_path, comando):
    incompatibili = descrizione(capsys, comando)["vincoli"]["incompatibili"]
    [vincolo] = [i for i in incompatibili if "estensioni" in i]
    assert vincolo["estensioni"] == [".geojson", ".json", ".parquet"]
    for estensione in vincolo["estensioni"]:
        file = tmp_path / f"area{estensione}"
        file.write_text('{"type":"Point","coordinates":[13.36,38.11]}')
        argomenti = [comando, *BASE[comando], "--file", str(file), "--livello", "x"]
        assert cli.main(argomenti) == 2
        assert "livello non vale per i file" in capsys.readouterr().err
