"""Compare ways to map vector soil polygons to vector parcel polygons.

Each method gets the same random sample of parcels. "exact" methods must agree on
the overlap areas; the centre point method is compared by the soil type it gives.

RUN:

python python/benchmark_overlay_methods.py \
    --parcels forecasting-2024/parcels-2024.gpkg \
    --soil maannos/maannoskokonaisuudet_wrb2014_pl_2007.shp \
    --sample 2000 --output benchmark.csv
"""

import argparse
import time

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from soil_overlay import EPSG, intersection_areas, read_polygons, subdivide


def by_code(parcel, code, area):
    table = pd.DataFrame({"parcel": parcel, "code": code, "area": area})
    return table.groupby(["parcel", "code"])["area"].sum()


def dominant(areas):
    return areas[areas > 0].groupby("parcel").idxmax().str[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--parcels", required=True, help="Parcel polygons")
    parser.add_argument("--soil", required=True, help="Soil polygons with SOIL_BODY")
    parser.add_argument("--sample", type=int, default=2000, help="Number of parcels to test")
    parser.add_argument("--max-vertices", type=int, default=256, help="Largest soil piece")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--output", help="CSV for the timings")
    args = parser.parse_args()

    soil = read_polygons(args.soil)
    soil["code"] = soil["SOIL_BODY"].str.split(".SB").str[1]
    soil = soil[["code", "geometry"]]
    parcels = read_polygons(args.parcels).sample(args.sample, random_state=args.seed)
    parcels = gpd.GeoDataFrame({"parcel": np.arange(len(parcels))}, geometry=parcels.geometry.values, crs=EPSG)

    start = time.perf_counter()
    pieces, source = subdivide(soil.geometry.values.to_numpy(), args.max_vertices)
    prepare_s = time.perf_counter() - start
    cut_soil = gpd.GeoDataFrame({"code": soil["code"].values[source]}, geometry=pieces, crs=EPSG)
    print(f"cut {len(soil)} soil polygons into {len(pieces)} pieces in {prepare_s:.1f} s (needed once)")

    def centre_point():
        points = parcels.set_geometry(parcels.centroid)
        hit = points.sjoin(soil, predicate="within").drop_duplicates("parcel")
        return by_code(hit["parcel"], hit["code"], 1.0)

    def overlay(soil_layer):
        hit = gpd.overlay(parcels, soil_layer, how="intersection", keep_geom_type=True)
        return by_code(hit["parcel"], hit["code"], hit.area)

    def pieces_and_shortcut():
        p, s, area = intersection_areas(parcels.geometry.values.to_numpy(), pieces)
        return by_code(p, cut_soil["code"].values[s], area)

    methods = {
        "centre point": centre_point,
        "geopandas overlay, whole soil polygons": lambda: overlay(soil),
        "geopandas overlay, cut soil polygons": lambda: overlay(cut_soil),
        "cut soil polygons + inside shortcut": pieces_and_shortcut,
    }
    results, rows = {}, []
    for name, method in methods.items():
        start = time.perf_counter()
        results[name] = method()
        rows.append({"method": name, "seconds": time.perf_counter() - start})
        print(f"  {name}: {rows[-1]['seconds']:.2f} s", flush=True)

    reference = results["geopandas overlay, whole soil polygons"]
    best = dominant(reference)
    for row in rows:
        areas = results[row["method"]]
        row["parcels_without_soil"] = len(parcels) - areas[areas > 0].index.get_level_values(0).nunique()
        row["same_dominant_soil_pct"] = 100 * (dominant(areas).reindex(best.index) == best).mean()
        if row["method"] != "centre point":
            row["max_area_difference_m2"] = areas.sub(reference, fill_value=0).abs().max()
    table = pd.DataFrame(rows)
    table["sample"] = len(parcels)
    print(table.round(4).to_string(index=False))
    if args.output:
        table.to_csv(args.output, index=False)


if __name__ == "__main__":
    main()
