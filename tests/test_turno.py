"""Le richieste non partono mai insieme."""

import os
import subprocess
import sys
import threading
import time
from itertools import pairwise

import pytest

import afn
from afn import turno

CODICE = """
import sys, time
from afn.turno import turno
with turno():
    with open(sys.argv[1], "a") as f:
        f.write(f"{time.time()} ")
        f.flush()
        time.sleep(0.2)
        f.write(f"{time.time()}\\n")
"""


@pytest.fixture(autouse=True)
def cache(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))


def _controlla(intervalli):
    intervalli.sort()
    for (inizio, fine), (dopo, _) in pairwise(intervalli):
        assert dopo >= fine
        assert dopo - inizio >= turno.INTERVALLO - 0.05


def test_processi_diversi(tmp_path):
    file = tmp_path / "tempi"
    comando = [sys.executable, "-c", CODICE, str(file)]
    processi = [subprocess.Popen(comando, env=os.environ) for _ in range(3)]
    assert [p.wait() for p in processi] == [0, 0, 0]
    intervalli = [tuple(map(float, r.split())) for r in file.read_text().splitlines()]
    assert len(intervalli) == 3
    _controlla(intervalli)


def test_thread_diversi():
    intervalli = []

    def lavora():
        with turno.turno():
            inizio = time.time()
            time.sleep(0.05)
            intervalli.append((inizio, time.time()))

    thread = [threading.Thread(target=lavora) for _ in range(3)]
    for t in thread:
        t.start()
    for t in thread:
        t.join()
    assert len(intervalli) == 3
    _controlla(intervalli)


def test_attesa_troppo_lunga(monkeypatch):
    monkeypatch.setattr(turno, "ATTESA_MASSIMA", 0.3)
    attesa = pytest.raises(afn.ErroreServizio, match="una alla volta")
    with turno.turno(), attesa, turno.turno():
        pass


def test_ogni_richiesta_passa_dal_turno(server, monkeypatch):
    presi = []
    vero = turno.turno

    def spia():
        presi.append(1)
        return vero()

    monkeypatch.setattr(afn.servizio, "turno", spia)
    afn.cerca(ente="VB")
    afn.fotoindici(foglio="249")
    assert len(presi) == len(server.richieste) + len(server.scaricati) == 3
