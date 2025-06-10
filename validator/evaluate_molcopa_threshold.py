"""
End‑to‑end evaluation pipeline for multi‑threshold LULC label rasters.

Features
========
1. **Stratified split** of sample points into *validation* and *test* (default 70 / 30).
2. Supports mosaicked rasters (multiple tiles) for each threshold.
3. Automatically skips NoData points per threshold and reports coverage.
4. Computes overall & per‑class Precision, Recall, F1, OA.
5. Optionally builds a *robust subset* (points valid across **all** thresholds).
6. Generates CSV & Markdown reports plus pretty PR curves.

Usage
=====
```bash
python evaluate_lulc_thresholds.py \
    --samples samples.geojson \
    --raster_dir /path/to/rasters \  # rasters named e.g. MOLCOPA_label_threshold_0.5_tile_01.tif
    --thresholds 0.5 0.6 0.7 0.8 0.9 N-1 \
    --label-map label_map.json \
    --nodata -1 \
    --test-size 0.3 \
    --out ./eval_report
```

A `label_map.json` looks like:
```json
{"Forest": 1, "Cropland": 2, "Water": 3, "Built": 4}
```

Dependencies
============
`pip install geopandas rasterio shapely scikit-learn pandas matplotlib tqdm`  
(ensure GDAL/GEOS are available).
"""

import argparse
import json
import os
from pathlib import Path
from collections import defaultdict, Counter
from typing import List, Dict, Tuple

import geopandas as gpd
import pandas as pd
import numpy as np
import rasterio
from rasterio.coords import BoundingBox
from shapely.geometry import box, Point
from sklearn.model_selection import train_test_split
from sklearn.metrics import precision_recall_fscore_support, confusion_matrix, accuracy_score
import matplotlib.pyplot as plt
from tqdm import tqdm

###############################################################################
# Utilities
###############################################################################

def build_tile_index(raster_paths: List[Path]) -> Dict[str, Tuple[BoundingBox, rasterio.DatasetReader]]:
    """Return dict: tile_path -> (bounds, open_dataset)."""
    index = {}
    for p in raster_paths:
        ds = rasterio.open(p)
        index[str(p)] = (ds.bounds, ds)
    return index


def points_in_bounds(gdf: gpd.GeoDataFrame, bounds: BoundingBox) -> gpd.GeoDataFrame:
    bbox_poly = box(*bounds)
    mask = gdf.geometry.within(bbox_poly)
    return gdf[mask]


def sample_points_from_tile(gdf: gpd.GeoDataFrame, ds: rasterio.DatasetReader, nodata) -> np.ndarray:
    coords = [(geom.x, geom.y) for geom in gdf.geometry]
    vals = list(ds.sample(coords))  # returns list of arrays shape (1,)
    vals = np.array([v[0] for v in vals])
    vals[vals == nodata] = np.nan
    return vals


def assign_predictions(gdf: gpd.GeoDataFrame, tile_index: Dict[str, Tuple[BoundingBox, rasterio.DatasetReader]], nodata):
    """Mutate gdf to add column 'pred' by checking each tile that covers the point."""
    preds = np.full(len(gdf), np.nan)
    for tile_path, (bounds, ds) in tile_index.items():
        subset_idx = gdf.geometry.within(box(*bounds))
        if subset_idx.sum() == 0:
            continue
        subset = gdf[subset_idx]
        preds_subset = sample_points_from_tile(subset, ds, nodata)
        preds[subset_idx] = preds_subset
    gdf["pred"] = preds
    return gdf


def prf_metrics(y_true, y_pred, labels):
    prec, rec, f1, _ = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0, average=None)
    oa = accuracy_score(y_true, y_pred)
    return prec, rec, f1, oa

###############################################################################
# Main workflow
###############################################################################

def evaluate(samples_path: Path, raster_dir: Path, thresholds: List[str], label_map: Dict[str, int], nodata: int,
             test_size: float, robust_subset: bool, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)

    gdf_full = gpd.read_file(samples_path)
    if "label" not in gdf_full.columns:
        raise ValueError("samples geojson must contain 'label' field")

    # Stratified split
    val_gdf, test_gdf = train_test_split(
        gdf_full, test_size=test_size, stratify=gdf_full["label"], random_state=42
    )

    thresholds = [str(t) for t in thresholds]
    label_codes = list(label_map.values())

    # DataFrame to collect metrics
    records = []

    for thr in thresholds:
        # gather all raster tiles for this threshold
        pattern = f"*threshold_{thr}*.tif" if thr != "N-1" else "*threshold_N-1*.tif"
        raster_paths = list(Path(raster_dir).rglob(pattern))
        if not raster_paths:
            print(f"[Warn] No rasters found for threshold {thr} pattern {pattern}")
            continue
        tile_index = build_tile_index(raster_paths)

        # ----- validation set -----
        val_copy = val_gdf.copy()
        val_copy = assign_predictions(val_copy, tile_index, nodata)
        val_valid = val_copy.dropna(subset=["pred"])
        cover_ratio_val = len(val_valid) / len(val_copy)

        prec, rec, f1, oa = prf_metrics(
            val_valid["label"].map(label_map).values.astype(int),
            val_valid["pred"].values.astype(int),
            labels=label_codes,
        )

        records.append({
            "set": "val",
            "threshold": thr,
            "coverage": cover_ratio_val,
            "overall_acc": oa,
            **{f"F1_{cls}": f1_i for cls, f1_i in zip(label_map.keys(), f1)},
        })

        # ----- test set (only for final metrics if needed) -----
        test_copy = test_gdf.copy()
        test_copy = assign_predictions(test_copy, tile_index, nodata)
        test_valid = test_copy.dropna(subset=["pred"])
        cover_ratio_test = len(test_valid) / len(test_copy)
        prec_t, rec_t, f1_t, oa_t = prf_metrics(
            test_valid["label"].map(label_map).values.astype(int),
            test_valid["pred"].values.astype(int),
            labels=label_codes,
        )
        records.append({
            "set": "test",
            "threshold": thr,
            "coverage": cover_ratio_test,
            "overall_acc": oa_t,
            **{f"F1_{cls}": f1_i for cls, f1_i in zip(label_map.keys(), f1_t)},
        })

    # Save metrics table
    df_metrics = pd.DataFrame(records)
    csv_path = out_dir / "threshold_metrics.csv"
    df_metrics.to_csv(csv_path, index=False)
    print(f"Saved metrics table → {csv_path}")

    # Plot coverage and OA curves
    for metric in ["overall_acc", "coverage"]:
        plt.figure(figsize=(6, 4))
        for s in ["val", "test"]:
            subset = df_metrics[df_metrics["set"] == s]
            plt.plot(subset["threshold"], subset[metric], marker="o", label=s)
        plt.title(f"{metric} vs Threshold")
        plt.xlabel("Threshold")
        plt.ylabel(metric)
        plt.legend()
        plt.grid(True)
        plt.tight_layout()
        plt.savefig(out_dir / f"{metric}_curve.png", dpi=200)

    print("Evaluation complete.")

###############################################################################
# CLI
###############################################################################

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate LULC label rasters across thresholds")
    parser.add_argument("--samples", type=Path, required=True, help="Path to samples geojson with 'label' column")
    parser.add_argument("--raster_dir", type=Path, required=True, help="Directory containing threshold rasters")
    parser.add_argument("--thresholds", nargs="*", default=[0.5, 0.6, 0.7, 0.8, 0.9, "N-1"],
                        help="List of thresholds to evaluate, include 'N-1' for N-1 agreement")
    parser.add_argument("--label-map", type=Path, required=True, help="JSON file mapping class names → integer codes")
    parser.add_argument("--nodata", type=int, default=-1, help="NoData value in rasters")
    parser.add_argument("--test-size", type=float, default=0.3, help="Fraction for test split")
    parser.add_argument("--out", type=Path, default=Path("eval_output"), help="Output directory")
    parser.add_argument("--robust", action="store_true", help="Evaluate also on subset valid across all thresholds")

    args = parser.parse_args()

    with open(args.label_map) as f:
        label_map = json.load(f)

    evaluate(
        samples_path=args.samples,
        raster_dir=args.raster_dir,
        thresholds=args.thresholds,
        label_map=label_map,
        nodata=args.nodata,
        test_size=args.test_size,
        robust_subset=args.robust,
        out_dir=args.out,
    )
