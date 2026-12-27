"""Ricerca nel catalogo dei fotogrammi."""

import json
from dataclasses import asdict, dataclass, field

from . import aree
from .errori import ErroreServizio, ErroreUso
from .servizio import FOTOGRAMMI, interroga

ENTI = ("AM", "EIRA", "ESACTA", "IGM", "IGNOTO", "INCERTO", "LW", "RAF", "SAF", "USAAF", "VB")
MINIATURE = "https://iccd-geodati.cultura.gov.it/afn-webgis/img/thumbs/"
P = "ftgm_4326_"
CAMPI = {
    "id": "ftgm_id",
    "ente": "voli_ente",
    "data": "voli_datx",
    "anno": "voli_dyea",
    "foglio": "stri_figm",
    "strisciata": "stri_nust",
    "fotogramma": "ftgm_nust",
    "negativi": "flat_ngtv_list",
    "scala": "stri_scla",
    "quota_m": "stri_quta",
    "focale_mm": "stri_flen",
    "macchina": "stri_cmra",
    "ripresa": "stri_trip",
    "volo": "voli_ttle",
    "supporti": "flat_supt_list",
    "anteprima": "flat_min",
}
RAGGRUPPABILI = ("ente", "foglio", "anno", "strisciata")
PAGINA = 2000
MAX_ID = 500
ORDINE = f"{P}voli_dyea DESC,{P}voli_dmon DESC,{P}voli_dday DESC,objectid"


@dataclass(frozen=True)
class Foto:
    """Un fotogramma. None significa che il catalogo non ha il dato."""

    id: int
    ente: str
    data: str | None
    anno: int | None
    foglio: str
    strisciata: str | None
    fotogramma: str | None
    negativi: list[str]
    scala: int | None
    quota_m: int | None
    focale_mm: float | None
    macchina: str | None
    ripresa: str | None
    volo: str | None
    supporti: str | None
    anteprima: str | None
    geometria: dict | None = field(default=None, repr=False)

    def dizionario(self) -> dict:
        """I campi descrittivi, senza la geometria."""
        d = asdict(self)
        del d["geometria"]
        return d


@dataclass(frozen=True)
class Conteggio:
    """Foto che rispondono alla ricerca e foto senza data scartate dal filtro anni."""

    totale: int
    senza_data_escluse: int


@dataclass(frozen=True)
class Risultato(Conteggio):
    """Foto restituite, che con massimo possono essere meno di totale."""

    foto: list[Foto]

    @property
    def troncato(self) -> bool:
        return len(self.foto) < self.totale

    def __iter__(self):
        return iter(self.foto)

    def __len__(self):
        return len(self.foto)

    def __getitem__(self, i):
        return self.foto[i]


@dataclass(frozen=True)
class Valore:
    valore: str | int | None
    foto: int


def _anteprima(url: str) -> str | None:
    """Il catalogo punta a un dominio dismesso: resta valida la parte da arcv_ in poi."""
    if not url or "arcv_" not in url:
        return None
    coda = url[url.index("arcv_") :]
    return MINIATURE + "/".join(p for p in coda.split("/") if p)


def _foto(attributi: dict, geometria: dict | None) -> Foto:
    v = {nome: attributi.get(P + campo) for nome, campo in CAMPI.items()}
    # Nel catalogo zero e stringa vuota vogliono dire "dato mancante"
    v = {k: (x.strip() if isinstance(x, str) else x) or None for k, x in v.items()}
    data = (v["data"] or "")[:10]
    v["data"] = None if data in ("", "????-??-??") else data
    v["negativi"] = [n.strip() for n in (v["negativi"] or "").split(",") if n.strip()]
    v["anteprima"] = _anteprima(v["anteprima"])
    if geometria:
        geometria = {"type": "Polygon", "coordinates": geometria["rings"]}
    return Foto(**v, geometria=geometria)


def _uguale(campo: str, valore: str) -> str:
    testo = str(valore).strip().replace("'", "''")
    if not testo:
        raise ErroreUso("un filtro ha un valore vuoto")
    return f"{P}{CAMPI[campo]}='{testo}'"


def _contiene(campo: str, valore: str, separatore: str) -> str:
    """Cerca un valore in un campo che può contenerne più di uno."""
    esatto = _uguale(campo, valore)
    colonna, testo = esatto.split("=", 1)
    testo = testo[1:-1]
    if any(c in testo for c in "%_"):
        raise ErroreUso(f"carattere non ammesso in {campo}: {valore}")
    forme = (f"{testo}{separatore}%", f"%{separatore}{testo}", f"%{separatore}{testo}{separatore}%")
    return "(" + " OR ".join([esatto, *(f"{colonna} LIKE '{f}'" for f in forme)]) + ")"


@dataclass(frozen=True)
class _Ricerca:
    where: str
    where_senza_data: str | None
    area: dict


def _ricerca(
    *,
    punto=None,
    riquadro=None,
    file=None,
    livello=None,
    geojson=None,
    comune=None,
    buffer=None,
    id=None,
    ente=None,
    anni=None,
    foglio=None,
    strisciata=None,
    fotogramma=None,
    negativo=None,
    con_anteprima=None,
    filtro_obbligatorio=True,
) -> _Ricerca:
    scelte = {
        "punto": (punto, aree.da_punto),
        "riquadro": (riquadro, aree.da_riquadro),
        "file": (file, lambda f: aree.da_file(f, livello)),
        "geojson": (geojson, aree.da_geojson),
        "comune": (comune, aree.da_comune),
    }
    date = [(v, f) for v, f in scelte.values() if v is not None]
    if len(date) > 1:
        raise ErroreUso("una sola area per volta: punto, riquadro, file, geojson o comune")
    if livello is not None and file is None:
        raise ErroreUso("livello richiede un file")
    if buffer is not None:
        if not date:
            raise ErroreUso("buffer richiede un'area")
        if not 0 < buffer <= 100_000:
            raise ErroreUso("buffer deve essere fra 1 e 100000 metri")

    dove = []
    if id is not None:
        richiesti = [id] if isinstance(id, int) else list(id)
        if not 1 <= len(richiesti) <= MAX_ID:
            raise ErroreUso(f"servono da 1 a {MAX_ID} id, non {len(richiesti)}")
        dove.append(f"{P}{CAMPI['id']} IN ({','.join(str(int(i)) for i in richiesti)})")
    if ente is not None:
        if ente.strip().upper() not in ENTI:
            raise ErroreUso(f"ente sconosciuto: {ente}. Ammessi: {', '.join(ENTI)}")
        dove.append(_uguale("ente", ente.upper()))
    if foglio is not None:
        dove.append(_contiene("foglio", str(foglio).strip().upper().lstrip("0"), "-"))
    if strisciata is not None:
        dove.append(_uguale("strisciata", strisciata))
    if fotogramma is not None:
        dove.append(_uguale("fotogramma", fotogramma))
    if negativo is not None:
        dove.append(_contiene("negativi", negativo, ", "))
    if con_anteprima is not None:
        dove.append(f"{P}{CAMPI['anteprima']}{'<>' if con_anteprima else '='}''")

    senza_data = None
    if anni is not None:
        dal, al = (anni, anni) if isinstance(anni, int) else anni
        if not 1800 <= dal <= al <= 2100:
            raise ErroreUso("anni non validi: servono uno o due anni in ordine, fra 1800 e 2100")
        colonna = P + CAMPI["anno"]
        senza_data = " AND ".join([*dove, f"{colonna}=0"])
        dove.append(f"{colonna} BETWEEN {dal} AND {al}")

    if filtro_obbligatorio and not dove and not date:
        raise ErroreUso("serve almeno un'area o un filtro: il catalogo ha oltre 165000 foto")

    area = {}
    if date:
        valore, converti = date[0]
        area = {
            **converti(valore),
            "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
        }
        if buffer is not None:
            area |= {"distance": buffer, "units": "esriSRUnit_Meter"}
    return _Ricerca(" AND ".join(dove) or "1=1", senza_data, area)


def _conta(where: str, area: dict) -> int:
    return interroga(FOTOGRAMMI, where=where, returnCountOnly="true", **area)["count"]


def _conteggio(r: _Ricerca) -> Conteggio:
    escluse = _conta(r.where_senza_data, r.area) if r.where_senza_data else 0
    return Conteggio(_conta(r.where, r.area), escluse)


def conta(**filtri) -> Conteggio:
    """Quante foto rispondono alla ricerca. Stessi filtri di cerca()."""
    return _conteggio(_ricerca(**filtri))


def cerca(*, massimo: int | None = None, geometria: bool = False, **filtri) -> Risultato:
    """Cerca le foto che toccano un'area e rispondono ai filtri.

    Area, al massimo una: punto=(lon, lat), riquadro=(ovest, sud, est, nord),
    file=percorso di un file spaziale (con livello, se ne ha più di uno), geojson=dict in
    WGS 84, comune=nome o codice ISTAT. buffer è in metri.
    Filtri: id (uno o più, al massimo 500), ente, anni (anno o coppia), foglio, strisciata, fotogramma, negativo,
    con_anteprima (True solo con, False solo senza). Senza massimo restituisce tutte le foto, dalla più recente;
    quelle senza data sono in fondo.
    """
    if massimo is not None and massimo < 1:
        raise ErroreUso("massimo deve essere almeno 1")
    r = _ricerca(**filtri)
    c = _conteggio(r)
    attese = c.totale if massimo is None else min(massimo, c.totale)
    foto: list[Foto] = []
    while len(foto) < attese:
        pagina = interroga(
            FOTOGRAMMI,
            where=r.where,
            outFields=",".join(P + c for c in CAMPI.values()),
            returnGeometry=str(geometria).lower(),
            outSR=4326,
            orderByFields=ORDINE,
            resultOffset=len(foto),
            resultRecordCount=min(PAGINA, attese - len(foto)),
            **r.area,
        )["features"]
        if not pagina:
            raise ErroreServizio(f"risposta incompleta: {len(foto)} foto su {attese}")
        foto += [_foto(f["attributes"], f.get("geometry")) for f in pagina]
    return Risultato(c.totale, c.senza_data_escluse, foto)


def valori(campo: str, **filtri) -> list[Valore]:
    """Valori presenti in un campo, con il numero di foto. Stessi filtri di cerca()."""
    if campo not in RAGGRUPPABILI:
        raise ErroreUso(f"campo non ammesso: {campo}. Ammessi: {', '.join(RAGGRUPPABILI)}")
    r = _ricerca(filtro_obbligatorio=False, **filtri)
    colonna = P + CAMPI[campo]
    dati = interroga(
        FOTOGRAMMI,
        where=r.where,
        groupByFieldsForStatistics=colonna,
        orderByFields=colonna,
        outStatistics=json.dumps(
            [
                {
                    "statisticType": "count",
                    "onStatisticField": "objectid",
                    "outStatisticFieldName": "n",
                }
            ]
        ),
        **r.area,
    )
    if dati.get("exceededTransferLimit"):
        raise ErroreServizio("troppi valori: aggiungi un filtro")
    return [
        Valore(f["attributes"][colonna] or None, f["attributes"]["n"]) for f in dati["features"]
    ]
