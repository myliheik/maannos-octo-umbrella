"""Shared functions: map vector soil polygons to vector parcel polygons.

The slow part of a polygon overlay is a small parcel meeting a huge soil polygon
(the largest one here has 1.46 million vertices): every intersection has to walk
the whole soil polygon. So the soil polygons are first cut into small pieces, and
only parcels that cross a piece boundary need a true geometric intersection.
"""

import os

import geopandas as gpd
import numpy as np
import shapely

EPSG = 3067  # ETRS-TM35FIN, metres


def read_polygons(path):
    """Read polygons in EPSG:3067, 2D and valid."""
    gdf = gpd.read_file(path)
    if gdf.crs is None:
        raise ValueError(f"{path} has no coordinate system")
    if gdf.crs.to_epsg() != EPSG:
        gdf = gdf.to_crs(EPSG)
    geom = shapely.force_2d(gdf.geometry.values.to_numpy())
    bad = ~shapely.is_valid(geom)
    if bad.any():
        geom[bad] = shapely.make_valid(geom[bad], method="structure", keep_collapsed=False)
        print(f"  repaired {bad.sum()} invalid polygons in {os.path.basename(path)}")
    return gdf.set_geometry(gpd.GeoSeries(geom, index=gdf.index, crs=EPSG))


def subdivide(geom, max_vertices=128):
    """Halve polygons along their longer side until each has at most max_vertices.

    Returns (pieces, index of the source polygon for each piece).
    """
    source = np.arange(len(geom))
    done_geom, done_source = [], []
    while len(geom):
        small = shapely.get_num_coordinates(geom) <= max_vertices
        done_geom.append(geom[small])
        done_source.append(source[small])
        geom, source = geom[~small], source[~small]
        if not len(geom):
            break
        x0, y0, x1, y1 = shapely.bounds(geom).T
        wide = (x1 - x0) >= (y1 - y0)
        xm = np.where(wide, (x0 + x1) / 2, x1)
        ym = np.where(wide, y1, (y0 + y1) / 2)
        first = shapely.box(x0, y0, xm, ym)
        second = shapely.box(np.where(wide, xm, x0), np.where(wide, y0, ym), x1, y1)
        halves = np.concatenate([shapely.intersection(geom, first),
                                 shapely.intersection(geom, second)])
        parts, owner = shapely.get_parts(halves, return_index=True)
        keep = shapely.get_dimensions(parts) == 2
        geom, source = parts[keep], np.concatenate([source, source])[owner[keep]]
    return np.concatenate(done_geom), np.concatenate(done_source)


def intersection_areas(parcels, soil):
    """Area of every parcel x soil piece pair.

    Returns (parcel index, soil index, area). A parcel wholly inside one piece
    keeps its own area and skips the intersection.
    """
    tree = shapely.STRtree(soil)
    p, s = tree.query(parcels, predicate="intersects")
    shapely.prepare(soil)
    inside = shapely.covers(soil[s], parcels[p])
    area = np.empty(len(p))
    area[inside] = shapely.area(parcels[p[inside]])
    cut = ~inside
    area[cut] = shapely.area(shapely.intersection(parcels[p[cut]], soil[s[cut]]))
    return p, s, area
