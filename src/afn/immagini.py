"""Anteprime delle foto e fotoindici: elenco e scarico."""

import json
import os
import urllib.parse
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from . import aree
from .catalogo import CAMPI, P, _anteprima
from .errori import ErroreAFN, ErroreServizio, ErroreUso
from .servizio import FOTOGRAMMI, interroga, scarica

FOTOINDICI = "https://iccd-geodati.cultura.gov.it/afn-webgis/img/fotoindici/"
MINIATURE = "https://iccd-geodati.cultura.gov.it/afn-webgis/img/fotoindici-miniature/"
FOGLI = (
    "https://iccd-geodati.cultura.gov.it/server/rest/services/Hosted/serie100_IGM/FeatureServer/0"
)
MAX_ANTEPRIME = 50


@dataclass(frozen=True)
class Fotoindice:
    """Scansione di una mappa con le strisciate dei voli su un foglio IGM."""

    id: str
    serie: str
    fogli: list[str]
    titolo: str
    nome: str
    url: str
    miniatura: str


@dataclass(frozen=True)
class Scaricato:
    """Un file salvato, o già presente nella cartella."""

    id: int | str
    percorso: str
    byte: int
    gia_presente: bool


def controlla_cartella(cartella) -> Path:
    percorso = Path(cartella)
    if percorso.exists() and not percorso.is_dir():
        raise ErroreUso(f"{cartella} non è una cartella")
    return percorso


def _salva(id_: int | str, url: str, destinazione: Path) -> Scaricato:
    percorso = destinazione.resolve()
    if percorso.exists():
        return Scaricato(id_, str(percorso), percorso.stat().st_size, True)
    # Prima la cartella: se non è scrivibile lo si scopre senza scaricare
    provvisorio = percorso.with_name(f".{percorso.name}.{os.getpid()}.part")
    try:
        percorso.parent.mkdir(parents=True, exist_ok=True)
        with provvisorio.open("wb") as f:
            dati = scarica(url)
            if not dati.startswith(b"\xff\xd8\xff"):
                raise ErroreServizio(f"la risposta non è un JPG: {url}")
            f.write(dati)
        provvisorio.replace(percorso)
    except OSError as e:
        raise ErroreAFN(f"non riesco a scrivere {percorso}: {e.strerror}") from e
    finally:
        provvisorio.unlink(missing_ok=True)
    return Scaricato(id_, str(percorso), len(dati), False)


def scarica_anteprime(id: int | Iterable[int], cartella=".") -> list[Scaricato]:
    """Scarica le anteprime delle foto con questi id, in file afn_ID.jpg.

    Se un id non esiste o la foto non ha un'anteprima, solleva ErroreServizio senza
    scaricare niente. I file già presenti non vengono toccati.
    """
    richiesti = list(dict.fromkeys([id] if isinstance(id, int) else id))
    if not 1 <= len(richiesti) <= MAX_ANTEPRIME:
        raise ErroreUso(f"servono da 1 a {MAX_ANTEPRIME} id, non {len(richiesti)}")
    destinazione = controlla_cartella(cartella)
    colonna_id, colonna_url = P + CAMPI["id"], P + CAMPI["anteprima"]
    trovate = interroga(
        FOTOGRAMMI,
        where=f"{colonna_id} IN ({','.join(str(int(i)) for i in richiesti)})",
        outFields=f"{colonna_id},{colonna_url}",
        returnGeometry="false",
    )["features"]
    url = {f["attributes"][colonna_id]: _anteprima(f["attributes"][colonna_url]) for f in trovate}
    problemi = []
    if inesistenti := [str(i) for i in richiesti if i not in url]:
        problemi.append(f"id inesistenti: {', '.join(inesistenti)}")
    if senza := [str(i) for i in richiesti if i in url and not url[i]]:
        problemi.append(f"foto senza anteprima: {', '.join(senza)}")
    if problemi:
        raise ErroreServizio(f"{'; '.join(problemi)}. Non ho scaricato niente")
    return [_salva(i, url[i], destinazione / f"afn_{i}.jpg") for i in richiesti]


def _parti(foglio: str) -> set[str]:
    """Il catalogo dei fotoindici scrive 001, quello delle foto 1. I fogli doppi hanno il -."""
    return {p.strip().upper().lstrip("0") for p in foglio.split("-")}


def _fotoindice(d: dict) -> Fotoindice:
    return Fotoindice(
        id=d["id"],
        serie=d["series"],
        fogli=[f.lstrip("0") for f in d["folder"]["sheets"]],
        titolo=d["folder"]["title"],
        nome=d["path"].rsplit("/", 1)[-1],
        url=FOTOINDICI + urllib.parse.quote(d["path"]),
        miniatura=MINIATURE + urllib.parse.quote(d["path"]),
    )


def fotoindici(*, foglio=None, punto=None, id=None) -> list[Fotoindice]:
    """Fotoindici di un foglio IGM, del foglio che contiene un punto (lon, lat), o per id."""
    if sum(x is not None for x in (foglio, punto, id)) != 1:
        raise ErroreUso("serve uno e uno solo fra foglio, punto e id")
    if foglio is not None and "" in (cercati := _parti(str(foglio))):
        raise ErroreUso(f"foglio non valido: '{foglio}'")
    if id is not None:
        richiesti = list(dict.fromkeys([id] if isinstance(id, str) else id))
        if not richiesti or "" in richiesti:
            raise ErroreUso("id vuoto")
    if punto is not None:
        trovati = interroga(
            FOGLI,
            outFields="sheet",
            returnGeometry="false",
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
            **aree.da_punto(punto),
        )["features"]
        cercati = {p for f in trovati for p in _parti(f["attributes"]["sheet"])}
        if not cercati:
            return []

    try:
        documenti = json.loads(scarica(FOTOINDICI + "catalogo-fotoindici.json"))["documents"]
        tutti = [_fotoindice(d) for d in documenti]
    except (ValueError, KeyError, TypeError) as e:
        raise ErroreServizio("il catalogo dei fotoindici ha una forma inattesa") from e
    if id is not None:
        per_id = {f.id: f for f in tutti}
        if mancanti := [i for i in richiesti if i not in per_id]:
            raise ErroreServizio(f"id inesistenti fra i fotoindici: {', '.join(mancanti)}")
        return [per_id[i] for i in richiesti]
    if punto is not None:
        return [f for f in tutti if cercati & set(f.fogli)]
    return [f for f in tutti if cercati <= set(f.fogli)]


def scarica_fotoindice(fotoindice: Fotoindice, cartella=".", *, miniatura=False) -> Scaricato:
    """Scarica un fotoindice con il nome del catalogo. Se il file c'è già non lo tocca.

    Con miniatura=True scarica la versione piccola, in un file che finisce con _miniatura.jpg.
    """
    nome, url = Path(fotoindice.nome), fotoindice.url
    if miniatura:
        nome, url = nome.with_stem(f"{nome.stem}_miniatura"), fotoindice.miniatura
    return _salva(fotoindice.id, url, controlla_cartella(cartella) / nome)
