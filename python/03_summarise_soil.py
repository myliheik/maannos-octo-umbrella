"""Check the metafile-YEAR-soil.csv files and summarise them by year and soil type.

RUN:

python python/03_summarise_soil.py --input forecasting-*/metafile-*-soil.csv --output soil_summary.csv
"""

import argparse
from pathlib import Path

import pandas as pd

FLAG = "ORG=1_MIN=0"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", required=True, nargs="+", help="metafile-YEAR-soil.csv files")
    parser.add_argument("--output", required=True, help="CSV: hectares by year and dominant soil type")
    args = parser.parse_args()

    checks, summary = [], []
    for path in sorted(args.input):
        df = pd.read_csv(path)
        year = int(Path(path).stem.split("-")[1])
        shares = df.filter(regex=r"^share_\d+$")
        found = df["SOIL"].notna()
        if not (shares[found].sum(axis=1) - df.loc[found, "soil_coverage"]).abs().lt(1e-3).all():
            raise ValueError(f"{path}: shares do not add up to soil_coverage")
        if not (df.loc[found, "soil_share"] == shares[found].max(axis=1)).all():
            raise ValueError(f"{path}: the soil type is not the one with the largest share")
        area = df["parcel_area_m2"]
        checks.append({
            "year": year, "parcels": len(df), "no_soil": (~found).sum(),
            "no_soil_area_pct": 100 * area[~found].sum() / area.sum(),
            "coverage_under_50_pct": (found & (df["soil_coverage"] < 0.5)).sum(),
            "organic_parcels_pct": 100 * df[FLAG].mean(),
            "organic_area_pct": 100 * (area * df["organic_share"]).sum() / (area * df["soil_coverage"]).sum(),
        })
        hectares = area.div(1e4).groupby([df["SOIL"], df["SB_WRB"], df[FLAG]]).agg(["size", "sum"])
        hectares.columns = ["parcels", "hectares"]
        summary.append(hectares.reset_index().assign(year=year))

    print(pd.DataFrame(checks).round(2).to_string(index=False))
    summary = pd.concat(summary, ignore_index=True)
    summary["SOIL"] = summary["SOIL"].astype(int)
    summary[FLAG] = summary[FLAG].astype(int)
    summary["hectares"] = summary["hectares"].round(1)
    summary[["year", "SOIL", "SB_WRB", FLAG, "parcels", "hectares"]].to_csv(args.output, index=False)


if __name__ == "__main__":
    main()
