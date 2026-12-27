"""Riga di comando: legge gli argomenti, chiama la libreria, formatta."""

import argparse
import csv
import json
import os
import re
import sys
from dataclasses import asdict

from . import __version__, testi
from .catalogo import ORDINI, RAGGRUPPABILI, Conteggio, Foto, Risultato, cerca, conta, valori
from .efoto import testo_efoto
from .errori import ErroreAFN, ErroreUso
from .immagini import controlla_cartella, fotoindici, scarica_anteprime, scarica_fotoindice
from .spaziale import controlla_uscita, salva

FORMATI = ("testo", "json", "csv", "geojson", "efoto")
MAX_PREDEFINITO = 100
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
    "file",
    "livello",
    "comune",
    "buffer",
    "id",
    "ente",
    "anni",
    "data",
    "senza_data",
    "volo",
    "scala",
    "quota",
    "focale",
    "foglio",
    "strisciata",
    "fotogramma",
    "negativo",
    "con_anteprima",
)


class _Parser(argparse.ArgumentParser):
    def __init__(self, *args, testo: str = "", **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)
        self.testo = testo
        self.aiuto_json = False

    def format_help(self):
        if self.aiuto_json:
            from .descrizione import descrivi

            return descrivi(self)
        return self.testo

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


def _data(testo: str):
    parti = testo.split("..")
    if len(parti) > 2:
        raise argparse.ArgumentTypeError(f"serve una data o un periodo A..B, non '{testo}'")
    return (parti[0], parti[-1])


def _numero_o_intervallo(testo: str):
    parti = testo.split("-")
    if len(parti) > 2 or not all(re.fullmatch(r"[0-9]+(\.[0-9]+)?", p) for p in parti):
        raise argparse.ArgumentTypeError(f"serve un numero o un intervallo A-B, non '{testo}'")
    return tuple(float(p) if "." in p else int(p) for p in (parti[0], parti[-1]))


def _elenco(testo: str) -> list[str]:
    return [x.strip() for x in testo.split(",")]


def _numeri_interi(testo: str) -> list[int]:
    return list(dict.fromkeys(_intero(x) for x in _elenco(testo)))


def _intero(testo: str) -> int:
    if not (testo.isascii() and testo.isdigit()):
        raise argparse.ArgumentTypeError(f"serve un numero intero da 0 in su, non '{testo}'")
    return int(testo)


def _parser(aiuto_json: bool = False) -> _Parser:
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
        p.add_argument("--id", type=_numeri_interi, action=_Unica)
        p.add_argument("--anni", type=_anni, action=_Unica)
        p.add_argument("--data", type=_data, action=_Unica)
        p.add_argument("--senza-data", action="store_true")
        p.add_argument("--volo", action=_Unica)
        for nome in ("scala", "quota", "focale"):
            p.add_argument(f"--{nome}", type=_numero_o_intervallo, action=_Unica)
        for nome in (
            "comune",
            "file",
            "livello",
            "ente",
            "foglio",
            "strisciata",
            "fotogramma",
            "negativo",
        ):
            p.add_argument(f"--{nome}", action=_Unica)
        anteprima = p.add_mutually_exclusive_group()
        anteprima.add_argument("--con-anteprima", action="store_true", default=None)
        anteprima.add_argument(
            "--senza-anteprima", action="store_false", dest="con_anteprima", default=None
        )
        p.add_argument("--json", action="store_true")
    p_anteprima = comandi.add_parser("anteprima", testo=testi.ANTEPRIMA)
    p_anteprima.add_argument("id", type=_intero, nargs="+")
    p_fotoindici = comandi.add_parser("fotoindici", testo=testi.FOTOINDICI)
    scelta = p_fotoindici.add_mutually_exclusive_group()
    scelta.add_argument("--foglio", action=_Unica)
    scelta.add_argument("--punto", type=_numeri(2, "LON,LAT"), action=_Unica)
    scelta.add_argument("--id", type=_elenco, action=_Unica)
    p_fotoindici.add_argument("--scarica", action="store_true")
    p_fotoindici.add_argument("--miniature", action="store_true")
    for p in (p_anteprima, p_fotoindici):
        p.add_argument("--cartella", action=_Unica)
        p.add_argument("--json", action="store_true")
    p_cerca.add_argument("--conta", action="store_true")
    p_cerca.add_argument("--max", type=_intero, action=_Unica)
    p_cerca.add_argument("--uscita", action=_Unica)
    p_cerca.add_argument("--ordine", choices=ORDINI, action=_Unica)
    p_cerca.add_argument("--formato", choices=FORMATI, action=_Unica)
    for p in (principale, *comandi.choices.values()):
        p.aiuto_json = aiuto_json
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
    riga = "\t".join(str(c) if c else "-" for c in campi)
    return riga if foto.centralita is None else f"{riga}\t{foto.centralita}"


def _stampa(r: Risultato, formato: str) -> None:
    if formato == "json":
        _json(
            {
                "totale": r.totale,
                "restituite": len(r),
                "senza_data_escluse": r.senza_data_escluse,
                "senza_misura_escluse": r.senza_misura_escluse,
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
    elif formato == "efoto" and len(r):
        print(testo_efoto(r))
    else:
        print("\n".join(_riga(f) for f in r) or "nessuna foto trovata")


def _filtri(args) -> dict:
    return {f: getattr(args, f) for f in FILTRI}


def _avvisi(args, filtri: dict, c: Conteggio) -> None:
    totale, senza_data = c.totale, c.senza_data_escluse
    if args.id and totale < len(args.id):
        _avviso(f"{len(args.id) - totale} id su {len(args.id)} inesistenti o esclusi dal resto")
        return
    if senza_data:
        if args.anni:
            _avviso(f"--anni ha escluso {senza_data} foto senza data che rispondono al resto")
        else:
            _avviso(
                f"--data ha escluso {senza_data} foto con data assente o incompleta, che "
                "potrebbero essere di quel periodo"
            )
    if c.senza_misura_escluse:
        _avviso(
            f"escluse {c.senza_misura_escluse} foto di cui il catalogo non ha scala, quota o "
            "focale: potrebbero rispondere anche loro"
        )
    if totale:
        return
    if args.con_anteprima:
        altre = conta(**filtri | {"con_anteprima": None}).totale
        if altre:
            _avviso(f"nessuna ha un'anteprima, ma senza --con-anteprima le foto sono {altre}")
            return
    _avviso(
        "zero risultati non vuol dire che la foto non esista: il catalogo online è parziale. "
        "Le carte dei voli possono segnalarne altre: afn fotoindici --help"
    )
    _avviso_coordinate(args.punto)


def _avviso_coordinate(punto) -> None:
    if punto and 35 <= punto[0] <= 48 and 6 <= punto[1] <= 19:
        _avviso("coordinate forse invertite: l'ordine è longitudine,latitudine")


def _cerca(args) -> None:
    filtri = _filtri(args)
    if args.json and args.formato not in (None, "json"):
        raise ErroreUso("--json equivale a --formato json: usa solo uno dei due")
    if args.uscita is not None:
        if args.conta or args.formato:
            raise ErroreUso("--uscita non si può usare con --conta o --formato")
        controlla_uscita(args.uscita)
    formato = "json" if args.json else args.formato or "testo"
    if args.conta:
        if args.max is not None:
            raise ErroreUso("--conta e --max si escludono")
        if args.ordine:
            raise ErroreUso("--conta e --ordine si escludono")
        if formato not in ("testo", "json"):
            raise ErroreUso(f"--conta non vale con --formato {formato}")
        c = conta(**filtri)
        if formato == "json":
            _json(asdict(c))
        else:
            print(c.totale)
        _avvisi(args, filtri, c)
        return
    predefinito = None if args.uscita else MAX_PREDEFINITO
    massimo = predefinito if args.max is None else args.max or None
    con_geometria = formato == "geojson" or args.uscita is not None
    ordine = args.ordine or "data"
    r = cerca(massimo=massimo, geometria=con_geometria, ordine=ordine, **filtri)
    if args.uscita is not None:
        percorso = salva(r, args.uscita) if len(r) else None
        if formato == "json":
            _json(
                {
                    "percorso": percorso,
                    "totale": r.totale,
                    "restituite": len(r),
                    "senza_data_escluse": r.senza_data_escluse,
                    "senza_misura_escluse": r.senza_misura_escluse,
                }
            )
        else:
            print(f"{percorso}\t{len(r)}" if percorso else "nessuna foto trovata")
    else:
        _stampa(r, formato)
    if r.troncato:
        _avviso(f"restituite {len(r)} foto su {r.totale}: usa --max 0 per averle tutte")
    _avvisi(args, filtri, r)


def _valori(args) -> None:
    filtri = _filtri(args)
    trovati = valori(args.campo, **filtri)
    if args.json:
        _json([{"valore": v.valore, "foto": v.foto} for v in trovati])
    else:
        righe = (f"{'-' if v.valore is None else v.valore}\t{v.foto}" for v in trovati)
        print("\n".join(righe) or "nessun valore trovato")
    if any((args.anni, args.data, args.scala, args.quota, args.focale)):
        c = conta(**filtri)
    else:
        c = Conteggio(sum(v.foto for v in trovati), 0, 0)
    _avvisi(args, filtri, c)


def _esito(s) -> str:
    return f"{s.percorso}\t{s.byte}\t{'già presente' if s.gia_presente else 'scaricato'}"


def _anteprima(args) -> None:
    scaricate = scarica_anteprime(args.id, args.cartella or ".")
    if args.json:
        _json([asdict(s) for s in scaricate])
    else:
        print("\n".join(f"{s.id}\t{_esito(s)}" for s in scaricate))


def _fotoindici(args) -> None:
    if args.cartella is not None and not args.scarica:
        raise ErroreUso("--cartella richiede --scarica")
    if args.miniature and not args.scarica:
        raise ErroreUso("--miniature richiede --scarica")
    controlla_cartella(args.cartella or ".")
    trovati = fotoindici(foglio=args.foglio, punto=args.punto, id=args.id)
    scaricati = []
    if args.scarica:
        for n, f in enumerate(trovati, 1):
            s = scarica_fotoindice(f, args.cartella or ".", miniatura=args.miniature)
            stato = "già presente" if s.gia_presente else "scaricato"
            print(f"afn: {n}/{len(trovati)} {f.nome} {stato}", file=sys.stderr)
            scaricati.append(s)
    if args.json:
        voci = [asdict(f) for f in trovati]
        _json([v | asdict(s) for v, s in zip(voci, scaricati)] if args.scarica else voci)
    elif args.scarica and trovati:
        print("\n".join(f"{s.id}\t{_esito(s)}" for s in scaricati))
    else:
        righe = (f"{f.id}\t{f.serie}\t{'-'.join(f.fogli)}\t{f.titolo}\t{f.nome}" for f in trovati)
        print("\n".join(righe) or "nessun fotoindice trovato")
    if not trovati:
        _avviso(
            "nessun foglio IGM 1:100.000 in quel punto"
            if args.punto
            else f"nessun fotoindice per il foglio {args.foglio}: controlla il numero"
        )
        _avviso_coordinate(args.punto)


COMANDI = {
    "cerca": _cerca,
    "valori": _valori,
    "anteprima": _anteprima,
    "fotoindici": _fotoindici,
}


def main(argomenti: list[str] | None = None) -> int:
    argomenti = sys.argv[1:] if argomenti is None else argomenti
    try:
        args = _parser(aiuto_json="--json" in argomenti).parse_args(argomenti)
        if not args.comando:
            raise ErroreUso(f"manca il comando: {', '.join(COMANDI)}. Vedi afn --help")
        COMANDI[args.comando](args)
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
