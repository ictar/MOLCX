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
python evaluate_molcopa_threshold.py \\
    --samples samples.geojson \\
    --label_colname "land_cover_label" \\
    --raster_dir /path/to/rasters \\  # rasters named e.g. MOLCOPA_label_threshold_0.5_tile_01.tif
    --thresholds 0.5 0.6 0.7 0.8 0.9 N-1 \\
    --legend legend.csv \\
    --nodata 255 \\
    --test-size 0.3 \\
    --out ./eval_report \\
    --robust
```

A `legend.csv` should contain columns `Label` and `Class code`.

Dependencies
============
`pip install geopandas rasterio shapely scikit-learn pandas matplotlib tqdm tabulate`  
(ensure GDAL/GEOS are available).
"""
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import argparse
from pathlib import Path
import glob
from typing import List, Dict, Tuple
import tempfile
import tarfile
from tqdm import tqdm

import random
import geopandas as gpd
import pandas as pd
import numpy as np
import rasterio
from rasterio.coords import BoundingBox

import matplotlib.pyplot as plt


from indices import evaluate_based_samples, assign_predictions
from error_matrix import plot_confusion_matrix

SEED = 42

np.random.seed(SEED)
random.seed(SEED)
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
    
###############################################################################
# Main workflow
###############################################################################

def evaluate(samples_path: Path, sample_col_name:str, raster_dir: Path, thresholds: List[str], label_map: Dict[str, int], nodata: int,
             robust_subset: bool, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    max_workers = 2#os.environ.get('MAX_WORKERS', max(1, os.cpu_count() - 1 if os.cpu_count() else 4))
    
    # Load samples
    gdf_full = gpd.read_file(samples_path)
    if sample_col_name not in gdf_full.columns:
        raise ValueError(f"samples geojson must contain '{sample_col_name}' field")
    print(f"Sample file {samples_path} is loaded.")
    
    thresholds = [str(t) for t in thresholds]
    label_codes = sorted(list(label_map.values()))
    label_names = []
    for code in label_codes:
        for name, c in label_map.items():
            if c == code:
                label_names.append(name)
                break
    print(f"Label codes: {label_codes}\nLabel names: {label_names}")
    
    # get predicted value for all samples, for all thresholds, in one gdf
    gdf_with_preds = gdf_full.copy()
    for extra_file_path in tqdm(glob.glob(str(raster_dir / f"M*_extra.tar.gz")), desc='Processing threshold rasters'):
        with tempfile.TemporaryDirectory() as temp_dir:
            with tarfile.open(extra_file_path, 'r:gz') as tar:
                tar.extractall(path=temp_dir, filter='fully_trusted')
            for thr in thresholds:
                pattern = f"M*_label_{thr}.tif"
                raster_paths = list(Path(temp_dir).rglob(pattern))
                if not raster_paths:
                    raise Exception(f"[Warn] No rasters found for threshold {thr} in extracted {extra_file_path}")
                if len(raster_paths) != 1:
                    raise Exception(f"[Warn] Found {len(raster_paths)} rasters for threshold {thr} in extracted {extra_file_path}, expected multiple tiles.")
                tile_index = build_tile_index(raster_paths)
                gdf_with_preds = assign_predictions(gdf_with_preds, tile_index, nodata, pred_col_name=f"pred_thr_{thr}")
                #print(f"[DEBUG] Assigned predictions for threshold {thr} from {extra_file_path}, current number of samples with predictions: {gdf_with_preds[[f'pred_thr_{thr}']].dropna().shape[0]}")
                # clear
                for _, (bounds, ds) in tile_index.items():
                    try:
                        ds.close()
                    except Exception:
                        pass
    if out_dir: gdf_with_preds.to_file(out_dir / f"samples_full_with_pred.geojson", driver="GeoJSON")
    print("Assigned predictions for all thresholds to samples.")


    # Evaluate for each threshold (overall)
    records = []
    for thr in thresholds:
        print(f"Evaludate threshod {thr} ...")
        pred_col_name = f"pred_thr_{thr}"
        record = evaluate_based_samples(gdf_with_preds, sample_col_name, tile_index=None, label_map=label_map, nodata=nodata, out_path=out_dir/f"samples_full_with_pred_{thr}.geojson", pred_col_name=pred_col_name)
        
        cm = record['confusion_matrix_array']
        ## plot confusion matrix
        plot_confusion_matrix(cm, label_names, f"Confusion Matrix - Threshold {thr} - Set full", out_dir / f"confusion_matrix_thr_{thr}_set_full.png")

        record['set'] = 'full'
        record['threshold'] = thr
        records.append(record)
    
            
    # ----- evaludate based a robust subset-----
    if robust_subset:
        print("Computing robust subset...")
        # find the robust subset: points valid across all thresholds
        valid_masks = []
        for thr in thresholds:
            pred_col_name = f"pred_thr_{thr}"
            valid_mask = ~gdf_with_preds[pred_col_name].isna()
            valid_count = valid_mask.sum()
            print(f"We have {valid_count} samples for threshold {thr}")
            valid_masks.append(valid_mask)

        robust_mask = np.logical_and.reduce(valid_masks)
        robust_gdf = gdf_with_preds[robust_mask].copy()

        if out_dir: robust_gdf.to_file(out_dir / f"samples_robust_with_pred.geojson", driver="GeoJSON")
        print(f"Robust subset size: {len(robust_gdf)} ({len(robust_gdf)/len(gdf_with_preds):.2%})")

        # 对 robust_gdf 在所有 thresholds 上进行评估
        for thr in thresholds:
            print(f"Evaludate threshod {thr} ...")
            pred_col_name = f"pred_thr_{thr}"
            record = evaluate_based_samples(robust_gdf, sample_col_name, tile_index=None, label_map=label_map, nodata=nodata, out_path=out_dir/f"samples_robust_with_pred_{thr}.geojson", pred_col_name=pred_col_name)
        
            cm = record['confusion_matrix_array']
            ## plot confusion matrix
            plot_confusion_matrix(cm, label_names, f"Confusion Matrix - Threshold {thr} - Set Robust", out_dir / f"confusion_matrix_thr_{thr}_set_robust.png")

            record['set'] = 'robust'
            record['threshold'] = thr
            record['coverage'] = len(robust_gdf) / len(gdf_with_preds)
            records.append(record)

    # Save metrics table
    df_metrics = pd.DataFrame(records)
    df_metrics = df_metrics.fillna(0)
    csv_path = out_dir / "threshold_metrics.csv"
    df_metrics.to_csv(csv_path, index=False)
    print(f"Saved metrics table → {csv_path}")
    
    # Plot coverage and OA curves
    for metric in ["overall_acc", "coverage"]:
        plt.figure(figsize=(6, 4))
        for s in ["full", "robust"]:
            subset = df_metrics[df_metrics["set"] == s]
            if not subset.empty:
                plt.plot(subset["threshold"], subset[metric], marker="o", label=s)
        plt.title(f"{metric} vs Threshold")
        plt.xlabel("Threshold")
        plt.ylabel(metric)
        plt.xticks(rotation=90)
        plt.grid(True)
        plt.tight_layout()
        plt.savefig(out_dir / f"{metric}_curve.png", dpi=200)

    # ----- Save markdown final report -----
    md_path = out_dir / "threshold_evaluation_report.md"
    with open(md_path, "w") as f:
        f.write("# MOLCOPA Threshold Evaluation Report\n\n")
        f.write(f"## Configuration\n\n")
        f.write(f"- Sample Path: {samples_path}\n")
        f.write(f"- Sample Column Name: {sample_col_name}\n")
        f.write(f"- Raster Folder: {raster_dir}\n")
        f.write(f"- Thresholds: {thresholds}\n")
        f.write(f"- Label To Code: {label_map}\n")
        f.write(f"- NoData: {nodata}\n")
        f.write(f"- Output Folder: {out_dir}\n")
        
        f.write(f"## Based on Samples\n\n")
        for s in df_metrics["set"].unique():
            subset = df_metrics[df_metrics["set"] == s]
            f.write(f"### Set: {s}\n\n")
            f.write(subset.to_markdown(index=False))
            f.write("\n\n")
            
        f.write(f"### Plots\n\n")
        for metric in ["overall_acc", "coverage"]:
            ppath = f"{metric}_curve.png"
            f.write(f"![{metric} curve](./{ppath})\n\n")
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
    parser.add_argument("--thresholds", nargs="*", default=['threshold_1', "threshold_N-1", "majority"],
                        help="List of thresholds to evaluate, include 'N-1' for N-1 agreement")
    parser.add_argument("--legend", type=Path, required=True, help="csv file mapping class names → integer codes")
    parser.add_argument("--nodata", type=int, default=255, help="NoData value in rasters")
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
        robust_subset=args.robust,
        out_dir=args.out,
    )
