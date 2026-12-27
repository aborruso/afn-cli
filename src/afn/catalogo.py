"""Ricerca nel catalogo dei fotogrammi."""

import json
import re
from calendar import monthrange
from dataclasses import asdict, dataclass, field, replace

from . import aree
from .centralita import centralita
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
RAGGRUPPABILI = ("ente", "foglio", "anno", "strisciata", "volo", "scala", "quota_m", "focale_mm")
PAGINA = 2000
MAX_ID = 500
ORDINI = ("data", "centralita")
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
    centralita: float | None = None
    geometria: dict | None = field(default=None, repr=False)

    def dizionario(self) -> dict:
        """I campi descrittivi, senza la geometria."""
        d = asdict(self)
        del d["geometria"]
        return d


@dataclass(frozen=True)
class Conteggio:
    """Foto che rispondono alla ricerca, e foto scartate solo perché manca un dato.

    senza_data_escluse: da anni o data, perché la data manca o è incompleta.
    senza_misura_escluse: da scala, quota o focale, perché il catalogo non ha quel numero.
    """

    totale: int
    senza_data_escluse: int
    senza_misura_escluse: int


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
    valore: str | int | float | None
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


def _estremi(testo: str) -> tuple[int, int]:
    """Il primo e l'ultimo giorno di AAAA, AAAA-MM o AAAA-MM-GG, come interi AAAAMMGG."""
    errore = ErroreUso(f"data non valida: '{testo}'. Serve AAAA, AAAA-MM o AAAA-MM-GG")
    if not re.fullmatch(r"[0-9]{4}(-[0-9]{2}){0,2}", testo):
        raise errore
    anno, mese, giorno = (*map(int, testo.split("-")), 0, 0)[:3]
    parti = testo.count("-")
    if not 1800 <= anno <= 2100 or (parti and not 1 <= mese <= 12):
        raise errore
    if parti == 2 and not 1 <= giorno <= monthrange(anno, mese)[1]:
        raise errore
    dal = anno * 10000 + (mese or 1) * 100 + (giorno or 1)
    # L'ultimo giorno del mese diventa 31: così un mese intero si confronta con numeri fissi
    if not giorno or giorno == monthrange(anno, mese)[1]:
        giorno = 31
    return dal, anno * 10000 + (mese or 12) * 100 + giorno


def _periodo(data) -> tuple[str, str]:
    """Condizioni per le foto di certo nel periodo e per quelle che potrebbero esserlo."""
    da, a = (data, data) if not isinstance(data, tuple) else data
    dal, al = _estremi(str(da))[0], _estremi(str(a))[1]
    if dal > al:
        raise ErroreUso("periodo non valido: la prima data deve precedere la seconda")
    anno, mese, giorno = f"{P}voli_dyea", f"{P}voli_dmon", f"{P}voli_dday"
    g = f"{anno}*10000"
    m = f"{g}+{mese}*100"
    completa = f"{mese}>0 AND {giorno}>0"
    solo_mese = f"{mese}>0 AND {giorno}=0"
    certe = (
        f"({completa} AND {m}+{giorno} BETWEEN {dal} AND {al})",
        f"({solo_mese} AND {m}+1>={dal} AND {m}+31<={al})",
        f"({mese}=0 AND {g}+101>={dal} AND {g}+1231<={al})",
    )
    forse = (
        f"{anno}=0",
        f"({solo_mese} AND {m}+31>={dal} AND {m}+1<={al} AND ({m}+1<{dal} OR {m}+31>{al}))",
        f"({mese}=0 AND {g}+1231>={dal} AND {g}+101<={al} AND ({g}+101<{dal} OR {g}+1231>{al}))",
    )
    return f"({anno}>0 AND ({' OR '.join(certe)}))", f"({' OR '.join(forse)})"


def _fra(nome: str, campo: str, valore) -> str:
    """Un numero o una coppia. Zero nel catalogo vuol dire dato mancante."""
    dal, al = valore if isinstance(valore, tuple) else (valore, valore)
    if not 0 < dal <= al:
        raise ErroreUso(f"{nome} non valida: servono uno o due numeri maggiori di 0, in ordine")
    return f"{P}{CAMPI[campo]} BETWEEN {dal} AND {al}"


@dataclass(frozen=True)
class _Ricerca:
    where: str
    where_senza_data: str | None
    where_senza_misura: str | None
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
    data=None,
    senza_data=False,
    volo=None,
    scala=None,
    quota=None,
    focale=None,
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

    if volo is not None:
        testo = str(volo).strip().upper().replace("'", "''")
        if not testo or any(c in testo for c in "%_"):
            raise ErroreUso(f"testo non ammesso in volo: '{volo}'")
        dove.append(f"UPPER({P}{CAMPI['volo']}) LIKE '%{testo}%'")
    misure = []
    for nome, campo, valore in (
        ("scala", "scala", scala),
        ("quota", "quota_m", quota),
        ("focale", "focale_mm", focale),
    ):
        if valore is not None:
            misure.append((_fra(nome, campo, valore), f"{P}{CAMPI[campo]}=0"))

    if (anni is not None) + (data is not None) + bool(senza_data) > 1:
        raise ErroreUso("anni, data e senza_data si escludono")
    if senza_data:
        dove.append(f"{P}{CAMPI['anno']}=0")
    con_misura = [fra for fra, _ in misure]
    where_escluse = None
    if data is not None:
        certe, forse = _periodo(data)
        where_escluse = " AND ".join([*dove, *con_misura, forse])
        dove.append(certe)
    if anni is not None:
        dal, al = (anni, anni) if isinstance(anni, int) else anni
        if not 1800 <= dal <= al <= 2100:
            raise ErroreUso("anni non validi: servono uno o due anni in ordine, fra 1800 e 2100")
        colonna = P + CAMPI["anno"]
        where_escluse = " AND ".join([*dove, *con_misura, f"{colonna}=0"])
        dove.append(f"{colonna} BETWEEN {dal} AND {al}")
    where_senza_misura = None
    if misure:
        # Manca almeno un dato, e quelli che ci sono rispettano i filtri
        compatibili = [f"({fra} OR {manca})" for fra, manca in misure]
        manca = " OR ".join(manca for _, manca in misure)
        where_senza_misura = " AND ".join([*dove, *compatibili, f"({manca})"])
        dove += con_misura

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
    return _Ricerca(" AND ".join(dove) or "1=1", where_escluse, where_senza_misura, area)


def _conta(where: str, area: dict) -> int:
    return interroga(FOTOGRAMMI, where=where, returnCountOnly="true", **area)["count"]


def _conteggio(r: _Ricerca) -> Conteggio:
    return Conteggio(
        _conta(r.where, r.area),
        _conta(r.where_senza_data, r.area) if r.where_senza_data else 0,
        _conta(r.where_senza_misura, r.area) if r.where_senza_misura else 0,
    )


def conta(**filtri) -> Conteggio:
    """Quante foto rispondono alla ricerca. Stessi filtri di cerca()."""
    return _conteggio(_ricerca(**filtri))


def cerca(
    *, massimo: int | None = None, geometria: bool = False, ordine: str = "data", **filtri
) -> Risultato:
    """Cerca le foto che toccano un'area e rispondono ai filtri.

    Area, al massimo una: punto=(lon, lat), riquadro=(ovest, sud, est, nord),
    file=percorso di un file spaziale (con livello, se ne ha più di uno), geojson=dict in
    WGS 84, comune=nome o codice ISTAT. buffer è in metri.
    Filtri: id (uno o più, al massimo 500), ente, anni (anno o coppia), data
    ("1943", "1943-08", "1943-08-27" o una coppia), senza_data (True: solo quelle senza anno), volo (testo contenuto nel titolo),
    scala, quota e focale (numero o coppia), foglio, strisciata, fotogramma, negativo,
    con_anteprima (True solo con, False solo senza). Senza massimo restituisce tutte le foto, dalla più recente;
    quelle senza data sono in fondo. Con ordine="centralita", che richiede punto senza buffer,
    vengono prima le foto in cui il punto è più lontano dai bordi, e il campo centralita è
    compilato.
    """
    if massimo is not None and massimo < 1:
        raise ErroreUso("massimo deve essere almeno 1")
    if ordine not in ORDINI:
        raise ErroreUso(f"ordine non ammesso: {ordine}. Ammessi: {', '.join(ORDINI)}")
    if ordine == "centralita":
        punto = filtri.get("punto")
        if punto is None or filtri.get("buffer") is not None:
            raise ErroreUso("l'ordine per centralità richiede un punto, senza buffer")
        tutte = cerca(geometria=True, **filtri)
        foto = [replace(f, centralita=centralita(punto, f.geometria)) for f in tutte]
        foto = sorted(foto, key=lambda f: -f.centralita)[:massimo]
        if not geometria:
            foto = [replace(f, geometria=None) for f in foto]
        return replace(tutte, foto=foto)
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
    return Risultato(c.totale, c.senza_data_escluse, c.senza_misura_escluse, foto)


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
