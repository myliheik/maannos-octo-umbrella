"""Cut the soil polygons into small pieces, once, so that every parcel overlay is fast.

RUN:

python python/01_prepare_soil.py \
    --soil maannos/maannoskokonaisuudet_wrb2014_pl_2007.shp \
    --output maannos/soil_pieces_2007.parquet
"""

import argparse
import time

import geopandas as gpd

from soil_overlay import EPSG, read_polygons, subdivide


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--soil", required=True, help="Soil polygons with SOIL_BODY and SB_WRB")
    parser.add_argument("--output", required=True, help="GeoParquet file for the soil pieces")
    parser.add_argument("--max-vertices", type=int, default=256, help="Largest soil piece")
    args = parser.parse_args()

    start = time.perf_counter()
    soil = read_polygons(args.soil)
    soil["SOIL"] = soil["SOIL_BODY"].str.split(".SB").str[1].astype(int)
    pieces, source = subdivide(soil.geometry.values.to_numpy(), args.max_vertices)
    result = gpd.GeoDataFrame(soil[["SOIL", "SB_WRB"]].iloc[source].reset_index(drop=True),
                              geometry=pieces, crs=EPSG)

    change = result.area.sum() / soil.area.sum() - 1
    if abs(change) > 1e-6:
        raise RuntimeError(f"Cutting changed the soil area by {change:.2e}")
    result.to_parquet(args.output)
    print(f"{len(soil)} polygons -> {len(result)} pieces in {time.perf_counter() - start:.0f} s: {args.output}")


if __name__ == "__main__":
    main()
