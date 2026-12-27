"""File spaziali. DuckDB può dover scaricare l'estensione: uv run pytest -m rete."""

import duckdb
import pytest
from conftest import RECORD

import afn
from afn import spaziale
from afn.catalogo import _foto

pytestmark = pytest.mark.rete
QUADRATO = {"rings": [[[13, 38], [13, 39], [14, 39], [13, 38]]]}


@pytest.fixture
def sql():
    with duckdb.connect() as c:
        c.execute("INSTALL spatial; LOAD spatial; SET geometry_always_xy = true")
        yield c


@pytest.mark.parametrize("estensione", spaziale.USCITE)
def test_andata_e_ritorno(tmp_path, sql, estensione):
    file = tmp_path / f"d'area{estensione}"
    foto = [_foto(RECORD | {"ftgm_4326_ftgm_id": i}, QUADRATO) for i in (1, 2)]
    assert afn.salva(foto, file) == str(file)
    assert [p.name for p in tmp_path.iterdir()] == [file.name]
    letto = spaziale.leggi(file)["geometries"]
    assert len(letto) == 2
    assert {tuple(v) for v in letto[0]["coordinates"][0]} == {(13, 38), (13, 39), (14, 39)}
    percorso = str(file).replace("'", "''")
    lettore = "read_parquet" if estensione == ".parquet" else "st_read"
    riga = sql.execute(f"SELECT id, data, negativi, scala FROM {lettore}('{percorso}')").fetchone()
    assert riga == (1, "1943-08-??", "295549; 62637", None)
    with pytest.raises(afn.ErroreUso, match="esiste già"):
        afn.salva(foto, file)


def _scrivi(sql, file, srs):
    punto = "st_transform(st_point(13.3615, 38.1157), 'EPSG:4326', 'EPSG:32633')"
    sql.execute(f"COPY (SELECT {punto} geom) TO '{file}' (FORMAT gdal, {srs})")


def test_riproiezione_e_sistema_mancante(tmp_path, sql):
    file = tmp_path / "p.shp"
    _scrivi(sql, file, "DRIVER 'ESRI Shapefile', SRS 'EPSG:32633'")
    lon, lat = spaziale.leggi(file)["geometries"][0]["coordinates"]
    assert (round(lon, 5), round(lat, 5)) == (13.3615, 38.1157)
    file.with_suffix(".prj").unlink()
    with pytest.raises(afn.ErroreUso, match="sistema di riferimento"):
        spaziale.leggi(file)


def test_piu_livelli(tmp_path):
    file = tmp_path / "due.kml"
    segno = "<Placemark><Point><coordinates>{},38</coordinates></Point></Placemark>"
    cartelle = "".join(
        f"<Folder><name>{n}</name>{segno.format(x)}</Folder>" for n, x in (("uno", 13), ("due", 14))
    )
    file.write_text(
        f'<kml xmlns="http://www.opengis.net/kml/2.2"><Document>{cartelle}</Document></kml>'
    )
    with pytest.raises(afn.ErroreUso, match="più livelli, indica quale: uno, due"):
        spaziale.leggi(file)
    assert spaziale.leggi(file, "due")["geometries"][0]["coordinates"][0] == 14
    with pytest.raises(afn.ErroreUso, match="non ha il livello tre"):
        spaziale.leggi(file, "tre")


def test_file_non_spaziale(tmp_path):
    file = tmp_path / "testo.gpkg"
    file.write_text("ciao")
    with pytest.raises(afn.ErroreUso, match="non è un file spaziale"):
        spaziale.leggi(file)


def _quadrato(ovest, est):
    return [[[ovest, 38], [ovest, 38.2], [est, 38.2], [est, 38], [ovest, 38]]]


def test_poligoni_sovrapposti_valgono_come_area_unica():
    insieme = {
        "type": "MultiPolygon",
        "coordinates": [_quadrato(13.2, 13.4), _quadrato(13.3, 13.5)],
    }
    fuso = {"type": "Polygon", "coordinates": _quadrato(13.2, 13.5)}
    assert afn.conta(geojson=insieme) == afn.conta(geojson=fuso)
    doppio = {"type": "MultiPolygon", "coordinates": [_quadrato(13.2, 13.4)] * 2}
    singolo = {"type": "Polygon", "coordinates": _quadrato(13.2, 13.4)}
    assert afn.conta(geojson=doppio) == afn.conta(geojson=singolo)


def test_livello_vuoto(tmp_path, sql):
    file = tmp_path / "vuoto.gpkg"
    sql.execute(
        f"COPY (SELECT st_point(1, 2) geom WHERE false) TO '{file}' "
        "(FORMAT gdal, DRIVER 'GPKG', SRS 'EPSG:4326')"
    )
    with pytest.raises(afn.ErroreUso, match="non contiene geometrie"):
        afn.conta(file=file)
