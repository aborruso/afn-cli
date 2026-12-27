"""Cerca le fotografie aeree catalogate dall'Aerofototeca Nazionale (ICCD)."""

from .catalogo import ENTI, Conteggio, Foto, Risultato, Valore, cerca, conta, valori
from .errori import ErroreAFN, ErroreServizio, ErroreUso

__version__ = "0.1.0"

__all__ = [
    "ENTI",
    "Conteggio",
    "ErroreAFN",
    "ErroreServizio",
    "ErroreUso",
    "Foto",
    "Risultato",
    "Valore",
    "cerca",
    "conta",
    "valori",
]
