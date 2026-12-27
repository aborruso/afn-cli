"""Quanto un punto è centrale in una foto, con la formula del WebGIS dell'ICCD.

È la distanza dal bordo più vicino divisa per il raggio del cerchio più grande che sta nel
fotogramma: 1 al centro, 0 sul bordo. Il WebGIS la calcola in UTM, qui basta Web Mercator:
entrambe conservano gli angoli e su pochi chilometri il rapporto cambia meno della tolleranza.
"""

import heapq
import math

TOLLERANZA = 0.002


def _mercatore(lon: float, lat: float) -> tuple[float, float]:
    return math.radians(lon), math.asinh(math.tan(math.radians(lat)))


def _distanza(x: float, y: float, anelli: list) -> float:
    """Distanza dal bordo, negativa fuori dal poligono."""
    dentro, minima = False, math.inf
    for anello in anelli:
        for (x1, y1), (x2, y2) in zip(anello, anello[1:] + anello[:1], strict=True):
            dx, dy = x2 - x1, y2 - y1
            lungo = dx * dx + dy * dy
            t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / lungo)) if lungo else 0
            minima = min(minima, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
            if (y1 > y) != (y2 > y) and x < dx * (y - y1) / dy + x1:
                dentro = not dentro
    return minima if dentro else -minima


def _raggio(anelli: list) -> float:
    """Raggio del cerchio inscritto più grande: si dividono in quattro i riquadri promettenti."""
    xs, ys = zip(*(v for a in anelli for v in a), strict=True)
    mx, my = (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2
    migliore, coda = 0.0, []

    def aggiungi(x, y, mx, my):
        nonlocal migliore
        d = _distanza(x, y, anelli)
        migliore = max(migliore, d)
        heapq.heappush(coda, (-(d + math.hypot(mx, my)), x, y, mx, my))

    aggiungi(min(xs) + mx, min(ys) + my, mx, my)
    while coda and -coda[0][0] - migliore > migliore * TOLLERANZA:
        _, x, y, mx, my = heapq.heappop(coda)
        if mx + my == 0:
            break
        mx, my = mx / 2, my / 2
        for sx in (-1, 1):
            for sy in (-1, 1):
                aggiungi(x + sx * mx, y + sy * my, mx, my)
    return max(migliore, -coda[0][0]) if coda else migliore


def centralita(punto: tuple[float, float], poligono: dict) -> float:
    """Da 0 a 1, con tre decimali. Il poligono è GeoJSON in WGS 84."""
    anelli = [[_mercatore(*v[:2]) for v in a] for a in poligono["coordinates"]]
    distanza = _distanza(*_mercatore(*punto), anelli)
    raggio = _raggio(anelli)
    return round(max(0, min(1, distanza / raggio)), 3) if raggio else 0.0
