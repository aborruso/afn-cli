"""Riga di comando: legge gli argomenti, chiama la libreria, formatta."""

import argparse
import csv
import json
import os
import re
import sys

from . import __version__, testi
from .catalogo import RAGGRUPPABILI, Foto, Risultato, cerca, conta, valori
from .errori import ErroreAFN, ErroreUso

FORMATI = ("testo", "json", "csv", "geojson")
MAX_PREDEFINITO = 100
FOTOINDICI = "https://iccd-geodati.cultura.gov.it/afn-webgis/?page=Fotoindici"
MESSAGGI = (
    (r"^unrecognized arguments: ", "argomenti sconosciuti: "),
    (r"^the following arguments are required: ", "manca: "),
    (r"^argument (\S+): ", r"\1: "),
    (r"expected one argument", "manca il valore"),
    (r"not allowed with argument (\S+)", r"non si può usare insieme a \1"),
    (r"invalid choice: (.+) \(choose from (.+)\)", r"valore non ammesso \1, ammessi: \2"),
)
FILTRI = (
    "punto",
    "riquadro",
    "geojson",
    "comune",
    "buffer",
    "ente",
    "anni",
    "foglio",
    "strisciata",
    "fotogramma",
    "negativo",
    "con_anteprima",
)


class _Parser(argparse.ArgumentParser):
    def __init__(self, *args, testo: str = "", **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)
        self._testo = testo

    def format_help(self):
        return self._testo

    def error(self, message):
        for modello, italiano in MESSAGGI:
            message = re.sub(modello, italiano, message)
        raise ErroreUso(message)


class _Unica(argparse.Action):
    """Un'opzione ripetuta è un errore: altrimenti varrebbe solo l'ultima, in silenzio."""

    def __call__(self, parser, namespace, valore, opzione=None):
        if getattr(namespace, self.dest) is not None:
            parser.error(f"{opzione} indicata più volte")
        setattr(namespace, self.dest, valore)


def _numeri(quanti: int, forma: str):
    def converti(testo: str):
        try:
            numeri = tuple(float(x) for x in testo.split(","))
        except ValueError:
            numeri = ()
        if len(numeri) != quanti:
            raise argparse.ArgumentTypeError(f"serve {forma}, non '{testo}'")
        return numeri

    return converti


def _anni(testo: str):
    parti = testo.split("-")
    if len(parti) > 2 or not all(p.isascii() and p.isdigit() for p in parti):
        raise argparse.ArgumentTypeError(f"serve un anno o un intervallo A-B, non '{testo}'")
    return int(parti[0]), int(parti[-1])


def _intero(testo: str) -> int:
    if not (testo.isascii() and testo.isdigit()):
        raise argparse.ArgumentTypeError(f"serve un numero intero da 0 in su, non '{testo}'")
    return int(testo)


def _parser() -> _Parser:
    principale = _Parser(prog="afn", testo=testi.PRINCIPALE)
    principale.add_argument("--version", action="version", version=f"afn {__version__}")
    comandi = principale.add_subparsers(dest="comando", metavar="COMANDO", parser_class=_Parser)
    p_cerca = comandi.add_parser("cerca", testo=testi.CERCA)
    p_valori = comandi.add_parser("valori", testo=testi.VALORI)
    p_valori.add_argument("campo", choices=RAGGRUPPABILI)
    for p in (p_cerca, p_valori):
        p.add_argument("--punto", type=_numeri(2, "LON,LAT"), action=_Unica)
        p.add_argument("--riquadro", type=_numeri(4, "OVEST,SUD,EST,NORD"), action=_Unica)
        p.add_argument("--buffer", type=_intero, action=_Unica)
        p.add_argument("--anni", type=_anni, action=_Unica)
        for nome in ("comune", "geojson", "ente", "foglio", "strisciata", "fotogramma", "negativo"):
            p.add_argument(f"--{nome}", action=_Unica)
        anteprima = p.add_mutually_exclusive_group()
        anteprima.add_argument("--con-anteprima", action="store_true", default=None)
        anteprima.add_argument(
            "--senza-anteprima", action="store_false", dest="con_anteprima", default=None
        )
        p.add_argument("--json", action="store_true")
    p_cerca.add_argument("--conta", action="store_true")
    p_cerca.add_argument("--max", type=_intero, action=_Unica)
    p_cerca.add_argument("--formato", choices=FORMATI, action=_Unica)
    return principale


def _avviso(testo: str) -> None:
    print(f"afn: avviso: {testo}", file=sys.stderr)


def _json(dati) -> None:
    print(json.dumps(dati, ensure_ascii=False, indent=2))


def _riga(foto: Foto) -> str:
    campi = (
        foto.data,
        foto.ente,
        foto.foglio,
        foto.strisciata,
        foto.fotogramma,
        ", ".join(foto.negativi),
        foto.scala,
        "sì" if foto.anteprima else "no",
    )
    return "\t".join(str(c) if c else "-" for c in campi)


def _stampa(r: Risultato, formato: str) -> None:
    if formato == "json":
        _json(
            {
                "totale": r.totale,
                "restituite": len(r),
                "senza_data_escluse": r.senza_data_escluse,
                "foto": [f.dizionario() for f in r],
            }
        )
    elif formato == "geojson":
        _json(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "id": f.id,
                        "geometry": f.geometria,
                        "properties": f.dizionario(),
                    }
                    for f in r
                ],
            }
        )
    elif formato == "csv":
        colonne = [c for c in Foto.__dataclass_fields__ if c != "geometria"]
        scrittore = csv.DictWriter(sys.stdout, colonne, lineterminator="\n")
        scrittore.writeheader()
        scrittore.writerows(f.dizionario() | {"negativi": "; ".join(f.negativi)} for f in r)
    else:
        print("\n".join(_riga(f) for f in r) or "nessuna foto trovata")


def _avvisi(args, filtri: dict, totale: int, senza_data: int) -> None:
    if senza_data:
        _avviso(f"--anni ha escluso {senza_data} foto senza data che rispondono al resto")
    if totale:
        return
    if args.con_anteprima:
        altre = conta(**filtri | {"con_anteprima": None}).totale
        if altre:
            _avviso(f"nessuna ha un'anteprima, ma senza --con-anteprima le foto sono {altre}")
            return
    _avviso(
        "zero risultati non vuol dire che la foto non esista: il catalogo online è parziale. "
        f"Vedi i fotoindici: {FOTOINDICI}"
    )
    if args.punto and 35 <= args.punto[0] <= 48 and 6 <= args.punto[1] <= 19:
        _avviso("coordinate forse invertite: l'ordine è longitudine,latitudine")


def _cerca(args, filtri: dict) -> None:
    if args.json and args.formato not in (None, "json"):
        raise ErroreUso("--json e --formato si escludono")
    formato = "json" if args.json else args.formato or "testo"
    if args.conta:
        if args.max is not None:
            raise ErroreUso("--conta e --max si escludono")
        if formato not in ("testo", "json"):
            raise ErroreUso(f"--conta non vale con --formato {formato}")
        c = conta(**filtri)
        if formato == "json":
            _json({"totale": c.totale, "senza_data_escluse": c.senza_data_escluse})
        else:
            print(c.totale)
        _avvisi(args, filtri, c.totale, c.senza_data_escluse)
        return
    massimo = MAX_PREDEFINITO if args.max is None else args.max or None
    r = cerca(massimo=massimo, geometria=formato == "geojson", **filtri)
    _stampa(r, formato)
    if r.troncato:
        _avviso(f"restituite {len(r)} foto su {r.totale}: usa --max 0 per averle tutte")
    _avvisi(args, filtri, r.totale, r.senza_data_escluse)


def _valori(args, filtri: dict) -> None:
    trovati = valori(args.campo, **filtri)
    if args.json:
        _json([{"valore": v.valore, "foto": v.foto} for v in trovati])
    else:
        righe = (f"{'-' if v.valore is None else v.valore}\t{v.foto}" for v in trovati)
        print("\n".join(righe) or "nessun valore trovato")
    senza_data = conta(**filtri).senza_data_escluse if args.anni else 0
    _avvisi(args, filtri, sum(v.foto for v in trovati), senza_data)


def main(argomenti: list[str] | None = None) -> int:
    try:
        args = _parser().parse_args(argomenti)
        if not args.comando:
            raise ErroreUso("manca il comando: cerca o valori. Vedi afn --help")
        filtri = {f: getattr(args, f) for f in FILTRI}
        {"cerca": _cerca, "valori": _valori}[args.comando](args, filtri)
        sys.stdout.flush()
    except ErroreUso as e:
        print(f"afn: uso non valido: {e}", file=sys.stderr)
        return 2
    except ErroreAFN as e:
        print(f"afn: errore: {e}", file=sys.stderr)
        return 1
    except BrokenPipeError:
        # Chi legge ha chiuso prima, per esempio con head
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return 0


if __name__ == "__main__":
    sys.exit(main())
