"""Il testo da incollare nella richiesta su eFoto, uguale a «Copia elenco» del WebGIS."""

from collections.abc import Iterable
from datetime import date

from .catalogo import Foto

MESI = [
    "gennaio",
    "febbraio",
    "marzo",
    "aprile",
    "maggio",
    "giugno",
    "luglio",
    "agosto",
    "settembre",
    "ottobre",
    "novembre",
    "dicembre",
]


def _data(anno: int, mese: int, giorno: int) -> str | None:
    nome = MESI[mese - 1] if mese else ""
    if anno and mese and giorno:
        try:
            date(anno, mese, giorno)
        except ValueError:
            return f"{giorno}/{mese}/{anno}"
        return f"{giorno} {nome} {anno}"
    if anno and giorno:
        return f"{anno}, giorno {giorno}"
    if anno:
        return f"{nome} {anno}".strip()
    if mese:
        return f"{giorno or ''} {nome} (anno non indicato)".strip()
    return f"giorno {giorno} (anno e mese non indicati)" if giorno else None


def _scheda(foto: Foto) -> str:
    # Come nel WebGIS, giorno, mese e anno ignoti restano 0
    parti = (foto.data or "").split("-")
    anno, mese, giorno = (int(p) if p.isdigit() else 0 for p in (parti + ["", "", ""])[:3])
    focale = foto.focale_mm
    righe = (
        (
            ("Ente produttore", foto.ente),
            ("Data del volo", _data(anno, mese, giorno)),
            ("Foglio IGM", foto.foglio),
        ),
        (
            ("Strisciata", foto.strisciata),
            ("Fotogramma", foto.fotogramma),
            ("Negativo AFN", ", ".join(foto.negativi)),
        ),
        (("Giorno", str(giorno)), ("Mese", str(mese)), ("Anno del volo", str(anno))),
        (
            ("Scala media (denominatore n di 1:n)", foto.scala),
            ("Quota di volo (m)", foto.quota_m),
        ),
        (
            ("Macchina fotografica", foto.macchina),
            ("Lunghezza focale (mm)", f"{focale:.10g}" if focale else None),
        ),
    )
    return "\n".join(" | ".join(f"{n}: {v or 'Non disponibile'}" for n, v in r) for r in righe)


def testo_efoto(foto: Iterable[Foto]) -> str:
    """Un elenco numerato, pronto da incollare nel modulo di richiesta di eFoto."""
    return "\n\n".join(f"{i}.\n{_scheda(f)}" for i, f in enumerate(foto, 1))
