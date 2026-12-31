# maannos-octo-umbrella

Maps the 2007 soil map (WRB 2014 classes) to the forecasting parcels of 2018–2026.

## Run

```sh
pip install -r python/requirements.txt
cd /path/to/Claude-maannos        # holds maannos/ and forecasting-YEAR/
REPO=/path/to/maannos-octo-umbrella

# Once: cut the soil polygons into small pieces (about 3 minutes, 520 MB file)
python $REPO/python/01_prepare_soil.py \
    --soil maannos/maannoskokonaisuudet_wrb2014_pl_2007.shp \
    --output maannos/soil_pieces_2007.parquet

# Each year: about 1 minute and 4 GB of memory
for YEAR in 2018 2019 2020 2021 2022 2023 2024 2025 2026; do
  python $REPO/python/02_map_soil_to_parcels.py \
    --parcels forecasting-$YEAR/parcels-$YEAR.gpkg \
    --metafile forecasting-$YEAR/metafile-$YEAR.csv \
    --soil-pieces maannos/soil_pieces_2007.parquet \
    --classes maannos/maannosluokat-added.txt \
    --output-dir forecasting-$YEAR
done

# Check the files and summarise them
python $REPO/python/03_summarise_soil.py --input forecasting-*/metafile-*-soil.csv --output soil_summary.csv
marimo edit $REPO/python/soil_results_notebook.py -- --summary soil_summary.csv
```

The result, `forecasting-YEAR/metafile-YEAR-soil.csv`, is the metafile with soil columns added.
They are described at the top of `python/02_map_soil_to_parcels.py`.

## Why the soil polygons are cut first

A plain overlay intersects each small parcel with whole soil polygons, and the largest of those has
1.46 million vertices. Cutting them into pieces of at most 256 vertices gives the same areas.
Parcels that lie inside one piece need no intersection at all.

2,000 random parcels of 2024, one core (`python/benchmark_overlay_methods.py`):

| Method | Time | Parcels without soil | Same dominant soil as the full overlay |
|---|---|---|---|
| Centre point in polygon | 1.3 s | 94 | 93.4 % |
| GeoPandas overlay, whole soil polygons | 77.7 s | 9 | 100 % |
| GeoPandas overlay, cut soil polygons | 5.7 s | 9 | 100 % |
| **Cut soil polygons + inside shortcut (used here)** | **0.8 s** | 9 | 100 % |

Cutting takes 30 s once, plus about 2 minutes to read the soil map and repair its invalid polygons.

## Good to know

- Parcels that cross a municipality border are several rows in the metafiles. Each row gets the soil
  of its own polygon, and `parcel_area_m2` is the area of that polygon. `PINTAALA` is the area of the
  whole field, in hectares up to 2022 and in ares from 2023.
- `maannosluokat-added.txt` is used for the organic/mineral flag because it is the only class table
  that covers every soil type of the 2007 map.
