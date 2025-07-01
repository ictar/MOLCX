"""
End‑to‑end evaluation pipeline for multi‑threshold LULC label rasters.

Features
========
1. **Stratified split** of sample points into *validation* and *test* (default 70 / 30).
2. Supports mosaicked rasters (multiple tiles) for each threshold.
3. Automatically skips NoData points per threshold and reports sample coverage (`num_of_valid_points/num_of_all_points`).
4. Computes overall & per‑class Precision, Recall, F1, OA.
5. Optionally builds a *robust subset* (points valid across **all** thresholds).
6. Generates CSV & Markdown reports plus pretty PR curves.

Usage
=====
```bash
python evaluate_molcopa_threshold.py \
    --samples samples.geojson \
    --label_colname "land_cover_label" \
    --raster_dir /path/to/rasters \  # rasters named e.g. MOLCOPA_label_threshold_0.5_tile_01.tif
    --thresholds 0.5 0.6 0.7 0.8 0.9 N-1 \
    --legend legend.csv \
    --nodata 255 \
    --test-size 0.3 \
    --out ./eval_report \
    --robust
```

A `legend.csv` should contain columns `Label` and `Class code`.

Dependencies
============
`pip install geopandas rasterio shapely scikit-learn pandas matplotlib tqdm tabulate`  
(ensure GDAL/GEOS are available).
"""

import argparse
from pathlib import Path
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

def sample_points_from_tile(gdf: gpd.GeoDataFrame, ds: rasterio.DatasetReader, nodata) -> np.ndarray:
    coords = [(geom.x, geom.y) for geom in gdf.geometry]
    vals = list(ds.sample(coords))  # returns list of arrays shape (1,)
    vals = np.array([v[0] for v in vals], dtype='float32')
    vals[vals == nodata] = np.nan
    return vals


def assign_predictions(gdf: gpd.GeoDataFrame, tile_index: Dict[str, Tuple[BoundingBox, rasterio.DatasetReader]], nodata):
    """Mutate gdf to add column 'pred' by checking each tile that covers the point."""
    preds = np.full(len(gdf), np.nan)
    for tile_path, (bounds, ds) in tile_index.items():
        # check: align CRS
        if gdf.crs != ds.crs:
            gdf = gdf.to_crs(ds.crs)
            
        print(gdf.crs, ds.crs)  # 确保一致
        print(ds.bounds)        # 检查 tile 边界
        print(ds.res)           # 分辨率
        print(ds.nodata, nodata)        # 检查是否有 NODATA

        # obtain points within this tile
        subset_idx = gdf.geometry.intersects(box(*bounds))
        if subset_idx.sum() == 0:
            continue
        subset = gdf[subset_idx]
        # sample tile values
        preds_subset = sample_points_from_tile(subset, ds, nodata)
        # get integer indices in the full gdf
        subset_indices = np.where(subset_idx)[0]

        for i, idx in enumerate(subset_indices):
            if np.isnan(preds[idx]) and not np.isnan(preds_subset[i]):
                preds[idx] = preds_subset[i]
    gdf["pred"] = preds
    print(gdf[['land_cover_label', "land_cover", "pred"]].head())       # 看几何坐标是否合理
    return gdf


def prf_metrics(y_true, y_pred, labels):
    prec, rec, f1, _ = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0, average=None)
    oa = accuracy_score(y_true, y_pred)
    return prec, rec, f1, oa

###############################################################################
# Main workflow
###############################################################################

def evaluate(samples_path: Path, sample_col_name:str, raster_dir: Path, thresholds: List[str], label_map: Dict[str, int], nodata: int,
             test_size: float, robust_subset: bool, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)

    gdf_full = gpd.read_file(samples_path)
    if sample_col_name not in gdf_full.columns:
        raise ValueError(f"samples geojson must contain '{sample_col_name}' field")

    # Stratified split
    val_gdf, test_gdf = train_test_split(
        gdf_full, test_size=test_size, stratify=gdf_full[sample_col_name], random_state=42
    )

    thresholds = [str(t) for t in thresholds]
    label_codes = list(label_map.values())

    # DataFrame to collect metrics
    records = []

    for thr in thresholds:
        # gather all raster tiles for this threshold
        pattern = f"M*threshold_{thr}*.tif" if thr != "softmax" else "M*_softmax*.tif"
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
        val_copy.to_file(out_dir / f"val_with_pred_thr_{thr}.geojson", driver="GeoJSON")

        prec, rec, f1, oa = prf_metrics(
            val_valid[sample_col_name].map(label_map).values.astype(int),
            val_valid["pred"].values.astype(int),
            labels=label_codes,
        )

        records.append({
            "set": "val",
            "threshold": thr,
            "supports": len(val_valid),
            "coverage": cover_ratio_val,
            "overall_acc": oa,
            **{f"Prec_{cls}": prec_i for cls, prec_i in zip(label_map.keys(), prec)},
            **{f"Rec_{cls}": rec_i for cls, rec_i in zip(label_map.keys(), rec)},
            **{f"F1_{cls}": f1_i for cls, f1_i in zip(label_map.keys(), f1)},
        })

        # ----- test set (only for final metrics if needed) -----
        test_copy = test_gdf.copy()
        test_copy = assign_predictions(test_copy, tile_index, nodata)
        test_valid = test_copy.dropna(subset=["pred"])
        cover_ratio_test = len(test_valid) / len(test_copy)
        test_copy.to_file(out_dir / f"test_with_pred_thr_{thr}.geojson", driver="GeoJSON")

        prec_t, rec_t, f1_t, oa_t = prf_metrics(
            test_valid[sample_col_name].map(label_map).values.astype(int),
            test_valid["pred"].values.astype(int),
            labels=label_codes,
        )
        records.append({
            "set": "test",
            "threshold": thr,
            "supports": len(test_valid),
            "coverage": cover_ratio_test,
            "overall_acc": oa_t,
            **{f"Prec_{cls}": prec_i for cls, prec_i in zip(label_map.keys(), prec_t)},
            **{f"Rec_{cls}": rec_i for cls, rec_i in zip(label_map.keys(), rec_t)},
            **{f"F1_{cls}": f1_i for cls, f1_i in zip(label_map.keys(), f1_t)},
        })
    
    # ----- evaludate based a robust subset-----
    if robust_subset:
        print("Computing robust subset...")
        valid_masks = []

        for thr in thresholds:
            pattern = f"M*threshold_{thr}*.tif" if thr != "softmax" else "M*_softmax*.tif"
            raster_paths = list(Path(raster_dir).rglob(pattern))
            if not raster_paths:
                continue
            tile_index = build_tile_index(raster_paths)
            val_copy = val_gdf.copy()
            val_copy = assign_predictions(val_copy, tile_index, nodata)
            valid_mask = ~val_copy["pred"].isna()
            valid_masks.append(valid_mask)

        # 逻辑与：所有阈值下都为有效预测点
        robust_mask = np.logical_and.reduce(valid_masks)
        robust_gdf = val_gdf[robust_mask].copy()

        print(f"Robust subset size: {len(robust_gdf)} ({len(robust_gdf)/len(val_gdf):.2%})")

        # 对 robust_gdf 在所有 thresholds 上进行评估
        for thr in thresholds:
            pattern = f"M*threshold_{thr}*.tif" if thr != "softmax" else "M*_softmax*.tif"
            raster_paths = list(Path(raster_dir).rglob(pattern))
            tile_index = build_tile_index(raster_paths)
            gdf_r = robust_gdf.copy()
            gdf_r = assign_predictions(gdf_r, tile_index, nodata)
            gdf_r = gdf_r.dropna(subset=["pred"])

            prec_r, rec_r, f1_r, oa_r = prf_metrics(
                gdf_r[sample_col_name].map(label_map).values.astype(int),
                gdf_r["pred"].values.astype(int),
                labels=label_codes,
            )

            records.append({
                "set": "robust",
                "threshold": thr,
                "supports": len(robust_gdf),
                "coverage": 1.0,
                "overall_acc": oa_r,
                **{f"Prec_{cls}": prec_i for cls, prec_i in zip(label_map.keys(), prec_r)},
                **{f"Rec_{cls}": rec_i for cls, rec_i in zip(label_map.keys(), rec_r)},
                **{f"F1_{cls}": f1_i for cls, f1_i in zip(label_map.keys(), f1_r)},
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
    
    # Save markdown summary table
    md_path = out_dir / "threshold_metrics.md"
    with open(md_path, "w") as f:
        f.write("# MOLCOPA Threshold Evaluation Report\n\n")
        for s in df_metrics["set"].unique():
            subset = df_metrics[df_metrics["set"] == s]
            f.write(f"## Set: {s}\n\n")
            f.write(subset.to_markdown(index=False))
            f.write("\n\n")
            
        f.write(f"## Plots\n\n")
        for metric in ["overall_acc", "coverage"]:
            ppath = f"{metric}_curve.png"
            f.write(f"![{metric} curve]({ppath})\n\n")
            f.write("\n\n")
            
    print(f"Saved markdown report → {md_path}")

    print("Evaluation complete.")

###############################################################################
# CLI
###############################################################################

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate LULC label rasters across thresholds")
    parser.add_argument("--samples", type=Path, required=True, help="Path to samples geojson")
    parser.add_argument("--label_colname", type=str, required=True, help="label column name of samples geojson")
    parser.add_argument("--raster_dir", type=Path, required=True, help="Directory containing threshold rasters")
    parser.add_argument("--thresholds", nargs="*", default=[0.8, 0.9, 1, "N-1", "softmax"],
                        help="List of thresholds to evaluate, include 'N-1' for N-1 agreement")
    parser.add_argument("--legend", type=Path, required=True, help="csv file mapping class names → integer codes")
    parser.add_argument("--nodata", type=int, default=255, help="NoData value in rasters")
    parser.add_argument("--test-size", type=float, default=0.3, help="Fraction for test split")
    parser.add_argument("--out", type=Path, default=Path("eval_output"), help="Output directory")
    parser.add_argument("--robust", action="store_true", help="Evaluate also on subset valid across all thresholds")

    args = parser.parse_args()

    legend_df = pd.read_csv(args.legend)
    legend_lst = legend_df.to_dict('records')
    label_map = { ele['Label']: ele['Class code'] for ele in legend_lst if "No data" not in ele['Label']}

    evaluate(
        samples_path=args.samples,
        sample_col_name=args.label_colname,
        raster_dir=args.raster_dir,
        thresholds=args.thresholds,
        label_map=label_map,
        nodata=args.nodata,
        test_size=args.test_size,
        robust_subset=args.robust,
        out_dir=args.out,
    )
