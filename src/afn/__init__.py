"""Cerca le fotografie aeree catalogate dall'Aerofototeca Nazionale (ICCD)."""

from .catalogo import ENTI, Conteggio, Foto, Risultato, Valore, cerca, conta, valori
from .efoto import testo_efoto
from .errori import ErroreAFN, ErroreServizio, ErroreUso
from .immagini import Fotoindice, Scaricato, fotoindici, scarica_anteprime, scarica_fotoindice
from .spaziale import salva

__version__ = "0.2.0"

__all__ = [
    "ENTI",
    "Conteggio",
    "ErroreAFN",
    "ErroreServizio",
    "ErroreUso",
    "Foto",
    "Fotoindice",
    "Risultato",
    "Scaricato",
    "Valore",
    "cerca",
    "conta",
    "fotoindici",
    "salva",
    "scarica_anteprime",
    "scarica_fotoindice",
    "testo_efoto",
    "valori",
]
