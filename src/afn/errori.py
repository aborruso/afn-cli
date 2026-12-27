class ErroreAFN(Exception):
    """Base degli errori di afn."""


class ErroreUso(ErroreAFN):
    """Richiesta non valida: va corretta, riprovare non serve."""


class ErroreServizio(ErroreAFN):
    """Il servizio non risponde, risponde con un errore o non ha la risorsa chiesta."""
