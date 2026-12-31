import importlib

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import shapely

from soil_overlay import EPSG, intersection_areas, subdivide

mapping = importlib.import_module("02_map_soil_to_parcels")


def test_subdivide_keeps_area_and_source():
    big = shapely.Point(0, 0).buffer(1000, quad_segs=500).difference(shapely.box(-100, -100, 100, 100))
    small = shapely.box(5000, 0, 5010, 10)
    pieces, source = subdivide(np.array([big, small]), 32)
    assert shapely.get_num_coordinates(pieces).max() <= 32
    area = np.bincount(source, shapely.area(pieces))
    assert area == pytest.approx([big.area, small.area])


def test_areas_match_plain_intersection():
    rng = np.random.default_rng(0)
    soil = shapely.buffer(shapely.points(rng.uniform(0, 1000, (30, 2))), 150, quad_segs=50)
    parcels = shapely.buffer(shapely.points(rng.uniform(0, 1000, (50, 2))), 30)
    pieces, source = subdivide(soil, 32)
    p, s, area = intersection_areas(parcels, pieces)
    got = np.zeros((50, 30))
    np.add.at(got, (p, source[s]), area)
    assert got == pytest.approx(shapely.area(shapely.intersection(parcels[:, None], soil[None])), abs=1e-6)


def test_soil_table():
    soil = gpd.GeoDataFrame({"SOIL": [400, 610, 610], "SB_WRB": ["Regosol", "Histosol", "Histosol"]},
                            geometry=[shapely.box(0, 0, 4, 10), shapely.box(4, 0, 7, 10), shapely.box(7, 0, 10, 10)],
                            crs=EPSG)
    parcels = gpd.GeoDataFrame(geometry=[
        shapely.box(0, 0, 10, 10),    # 400 is the largest polygon, 610 the largest type
        shapely.box(-5, 0, 5, 10),    # half outside the map
        shapely.box(50, 50, 60, 60),  # outside the map
    ], crs=EPSG)
    out = mapping.soil_table(parcels, soil, pd.Series({400: 0, 610: 1}))
    assert out["SOIL"].tolist() == [610, 400, pd.NA]
    assert out["ORG=1_MIN=0"].tolist() == [1, 0, pd.NA]
    assert out["soil_coverage"].tolist() == pytest.approx([1, 0.5, 0])
    assert out["organic_share"].tolist()[:2] == pytest.approx([0.6, 0.1])
    assert out["share_400"].tolist()[:2] == pytest.approx([0.4, 0.4])


def test_overlapping_soil_is_scaled():
    soil = gpd.GeoDataFrame({"SOIL": [400, 610], "SB_WRB": ["a", "b"]},
                            geometry=[shapely.box(0, 0, 10, 10), shapely.box(0, 0, 10, 5)], crs=EPSG)
    parcels = gpd.GeoDataFrame(geometry=[shapely.box(0, 0, 10, 10)], crs=EPSG)
    out = mapping.soil_table(parcels, soil, pd.Series({400: 0, 610: 1}))
    assert out["soil_coverage"][0] == pytest.approx(1)
    assert out["share_400"][0] == pytest.approx(2 / 3)


def test_mixed_flags_are_refused(tmp_path):
    path = tmp_path / "classes.txt"
    path.write_text("MAANNOSLUOKKA;ORG=1_MIN=0\n14.SB610;1\n15.SB610;0 \n")
    with pytest.raises(ValueError, match="610"):
        mapping.read_flags(path)
