"""Una richiesta alla volta verso i servizi pubblici, su tutta la macchina.

Il lock è su file, uno per utente: due comandi afn insieme, o due thread che usano la
libreria, non producono mai richieste in parallelo. Fra un invio e il successivo passa
almeno INTERVALLO, misurato fra tutti i processi.
"""

import os
import time
from contextlib import contextmanager
from pathlib import Path

import portalocker

from .errori import ErroreAFN, ErroreServizio

INTERVALLO = 0.5
ATTESA_MASSIMA = 300


def _file() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "afn" / "richieste.lock"


@contextmanager
def turno():
    """Aspetta il proprio turno e lo tiene fino alla fine della richiesta."""
    percorso = _file()
    try:
        percorso.parent.mkdir(parents=True, exist_ok=True)
        lock = portalocker.Lock(
            percorso,
            mode="a+",
            timeout=ATTESA_MASSIMA,
            check_interval=0.1,
            flags=portalocker.LOCK_EX | portalocker.LOCK_NB,
        )
        file = lock.acquire()
    except portalocker.exceptions.LockException as e:
        raise ErroreServizio(
            f"altri comandi afn occupano il servizio da {ATTESA_MASSIMA} secondi: le richieste "
            "partono una alla volta. Aspetta che finiscano"
        ) from e
    except OSError as e:
        raise ErroreAFN(f"non riesco a scrivere {percorso}: {e.strerror}") from e
    try:
        file.seek(0)
        try:
            passato = time.time() - float(file.read())
        except ValueError:
            passato = INTERVALLO
        if 0 <= passato < INTERVALLO:
            time.sleep(INTERVALLO - passato)
        file.truncate(0)
        file.write(str(time.time()))
        file.flush()
        yield
    finally:
        lock.release()
