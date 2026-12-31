"""Add the dominant soil type, soil type shares and organic/mineral flag to a metafile.

Writes <metafile name>-soil.csv: all metafile rows and columns unchanged, plus

  parcel_area_m2   area of the parcel polygon
  soil_coverage    share of the parcel covered by the soil map (0-1)
  SOIL, SB_WRB     dominant soil type: the largest overlap with the parcel
  soil_share       share of the parcel with the dominant soil type
  ORG=1_MIN=0      flag of the dominant soil type (1 organic, 0 mineral)
  organic_share    share of the parcel with any organic soil type
  share_<SOIL>     share of the parcel with each soil type

Shares are of the whole parcel area, so share_* add up to soil_coverage. Parcels that
the soil map does not cover are kept: soil_coverage is 0 and the soil columns are empty.

RUN (after 01_prepare_soil.py):

python python/02_map_soil_to_parcels.py \
    --parcels forecasting-2024/parcels-2024.gpkg \
    --metafile forecasting-2024/metafile-2024.csv \
    --soil-pieces maannos/soil_pieces_2007.parquet \
    --classes maannos/maannosluokat-added.txt \
    --output-dir forecasting-2024
"""

import argparse
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from soil_overlay import intersection_areas, read_polygons

FLAG = "ORG=1_MIN=0"


def read_flags(path):
    """Organic flag per SOIL code from a class table such as '14.SB610;1'."""
    table = pd.read_csv(path, sep=None, engine="python")
    code = table.iloc[:, 0].str.split(".SB").str[1].astype(int)
    flags = table[FLAG].astype(int).groupby(code).agg(["min", "max"])
    mixed = flags.index[flags["min"] != flags["max"]].tolist()
    if mixed:
        raise ValueError(f"{path} gives both flags for soil types {mixed}")
    return flags["min"]


def soil_table(parcels, soil, flags):
    """Soil columns for each parcel, in the order of parcels."""
    missing = sorted(set(soil["SOIL"]) - set(flags.index))
    if missing:
        raise ValueError(f"No {FLAG} value for soil types {missing}")
    names = soil.drop_duplicates("SOIL").set_index("SOIL")["SB_WRB"]
    codes = np.sort(names.index.to_numpy())
    parcel_area = parcels.area.to_numpy()

    p, s, area = intersection_areas(parcels.geometry.values.to_numpy(), soil.geometry.values.to_numpy())
    areas = np.zeros((len(parcels), len(codes)))
    np.add.at(areas, (p, np.searchsorted(codes, soil["SOIL"].to_numpy()[s])), area)

    # Soil polygons overlap each other in a few places: scale those shares to sum to 1.
    total = areas.sum(axis=1)
    print(f"  {(total > parcel_area * 1.001).sum()} parcels lie on overlapping soil polygons (shares scaled)")
    shares = areas / np.maximum(total, parcel_area)[:, None]

    found = total > 0
    top = shares.argmax(axis=1)
    organic = flags.loc[codes].to_numpy()
    out = pd.DataFrame({
        "parcel_area_m2": parcel_area.round(2),
        "soil_coverage": shares.sum(axis=1),
        "SOIL": pd.array(codes[top], dtype="Int64"),
        "SB_WRB": names.loc[codes].to_numpy()[top],
        "soil_share": shares.max(axis=1),
        FLAG: pd.array(organic[top], dtype="Int64"),
        "organic_share": shares @ organic,
    })
    out = pd.concat([out, pd.DataFrame(shares, columns=[f"share_{c}" for c in codes])], axis=1)
    out.loc[~found, out.columns[2:]] = pd.NA
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--parcels", required=True, help="Parcel polygons with parcelID")
    parser.add_argument("--metafile", required=True, help="CSV with parcelID")
    parser.add_argument("--soil-pieces", required=True, help="Output of 01_prepare_soil.py")
    parser.add_argument("--classes", required=True, help=f"Class table with {FLAG}")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()

    start = time.perf_counter()
    print(args.parcels)
    # As text, so that the original columns are written back exactly as they were.
    meta = pd.read_csv(args.metafile, dtype=str, keep_default_na=False)
    parcels = read_polygons(args.parcels)
    for name, ids in (("metafile", meta["parcelID"]), ("parcels", parcels["parcelID"])):
        if ids.duplicated().any():
            raise ValueError(f"Duplicate parcelID in {name}")
    if set(meta["parcelID"]) != set(parcels["parcelID"]):
        raise ValueError("The metafile and the parcel polygons have different parcelIDs")

    soil = soil_table(parcels, gpd.read_parquet(args.soil_pieces), read_flags(args.classes))
    soil.insert(0, "parcelID", parcels["parcelID"].to_numpy())
    result = meta.merge(soil, on="parcelID", how="left", validate="one_to_one")

    output = Path(args.output_dir) / f"{Path(args.metafile).stem}-soil.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(output, index=False, float_format="%.6g")
    print(f"  {result['SOIL'].isna().sum()} of {len(result)} parcels have no soil type")
    print(f"  {output} in {time.perf_counter() - start:.0f} s")


if __name__ == "__main__":
    main()
