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
import itertools
import os
import argparse
from pathlib import Path
from typing import List, Dict, Tuple
import concurrent.futures

import functools
import random
import geopandas as gpd
import pandas as pd
import numpy as np
import rasterio
from rasterio.coords import BoundingBox

from sklearn.model_selection import train_test_split

import matplotlib.pyplot as plt

from stats import compute_class_area, plot_class_stats_by
from comparator import calc_consistency_matrix, plot_consistency_matrix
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

def process_class_area_evaluation(item: tuple):
    thr, raster_paths = item
    if not raster_paths: return []
        
    # class areas evaluation
    try:
        class_area_stats = compute_class_area(raster_paths)
        for ele in class_area_stats:
            ele['threshold'] = thr
        return class_area_stats
    except Exception as e:
        print(f"Error when processing class area evaluation for {thr} : {e}")
        return []
      
def process_class_consistency_evaluation(pair, thresholds_flist, label_map, nodata, out_dir):
    thr1, thr2 = pair
    print(f"Calculate consistency matrix between threshod {thr1} and {thr2}")
    tiles1 = thresholds_flist.get(thr1)
    tiles2 = thresholds_flist.get(thr2)

    if not tiles1 or not tiles2:
        print(f"Skip {pair}: At least one of the list is empty")
        return None
    try:
        # calculate
        total_cm = calc_consistency_matrix(tiles1, tiles2, list(label_map.values()), nodata, normalize=True)
        # plot
        plot_consistency_matrix(total_cm, list(label_map.keys()), thr2, thr1, out_path=out_dir / f"{thr1}_{thr2}_consistency_matrix.png")
        # save csv
        df_total_cm = pd.DataFrame(total_cm)
        df_total_cm.to_csv(out_dir / f"{thr1}_{thr2}_consistency_matrix.csv", index=False)
        # return result
        return (thr1, thr2), df_total_cm
    except Exception as e:
        print(f"Error when process class consistency evaluaton for ({thr1}, {thr2}): {e}")
        return None 
    
###############################################################################
# Main workflow
###############################################################################

def evaluate(samples_path: Path, sample_col_name:str, raster_dir: Path, thresholds: List[str], label_map: Dict[str, int], nodata: int,
             test_size: float, robust_subset: bool, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    max_workers = 2#os.environ.get('MAX_WORKERS', max(1, os.cpu_count() - 1 if os.cpu_count() else 4))

    # Load samples
    gdf_full = gpd.read_file(samples_path)
    if sample_col_name not in gdf_full.columns:
        raise ValueError(f"samples geojson must contain '{sample_col_name}' field")
    print(f"Sample file {samples_path} is loaded.")

    thresholds = [str(t) for t in thresholds]
    code2label = {v:k for k, v in label_map.items()} # code -> label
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
    thresholds_flist = {}
    for thr in thresholds:
        pattern = f"M*_label_{thr}.tif"
        raster_paths = list(Path(raster_dir).rglob(pattern))
        thresholds_flist[thr] = raster_paths
        tile_index = build_tile_index(raster_paths)
        gdf_with_preds = assign_predictions(gdf_with_preds, tile_index, nodata, pred_col_name=f"pred_thr_{thr}")
        # clear
        for _, (bounds, ds) in tile_index.items():
            try:
                ds.close()
            except Exception:
                pass

    if out_dir: gdf_with_preds.to_file(out_dir / f"samples_full_with_pred.geojson", driver="GeoJSON")
    print("Assigned predictions for all thresholds to samples.")

    # Stratified split
    val_gdf, test_gdf = None, None
    if test_size == 0:
        val_gdf = gdf_with_preds.copy()
    elif test_size == 1:
        test_gdf = gdf_with_preds.copy()
    else:
        val_gdf, test_gdf = train_test_split(
            gdf_with_preds, test_size=test_size, stratify=gdf_with_preds[sample_col_name], random_state=SEED
        )
        
    # DataFrame to collect metrics
    records = []

    for thr in thresholds:
        print(f"Evaludate threshod {thr} ...")
        pred_col_name = f"pred_thr_{thr}"
        # ----- validation set -----
        if val_gdf is not None:
            print(f"\tUsing validation set ...")
            val_copy = val_gdf.copy()
            record = evaluate_based_samples(val_copy, sample_col_name, tile_index=None, label_map=label_map, nodata=nodata, out_path=out_dir/f"val_with_pred_thr_{thr}.geojson", pred_col_name=pred_col_name)

            cm = record['confusion_matrix_array']
            ## plot confusion matrix
            plot_confusion_matrix(cm, label_names, f"Confusion Matrix - Threshold {thr} - Set validate", out_dir / f"confusion_matrix_thr_{thr}_set_validate.png")
            record['set'] = 'validation'
            record['threshold'] = thr
            records.append(record)

        # ----- test set (only for final metrics if needed) -----
        if test_gdf is not None:
            print(f"\tUsing testing set ...")
            test_copy = test_gdf.copy()
            record = evaluate_based_samples(test_copy, sample_col_name, tile_index=None, label_map=label_map, nodata=nodata, out_path=out_dir/f"samples_test_with_pred_thr_{thr}.geojson", pred_col_name=pred_col_name)

            cm = record['confusion_matrix_array']
            ## plot confusion matrix
            plot_confusion_matrix(cm, label_names, f"Confusion Matrix - Threshold {thr} - Set test", out_dir / f"confusion_matrix_thr_{thr}_set_test.png")

            record['set'] = 'test'
            record['threshold'] = thr
            records.append(record)
            
    # ----- evaludate based a robust subset-----
    if robust_subset:
        print("Computing robust subset...")
        valid_masks = []

        for thr in thresholds:
            pred_col_name = f"pred_thr_{thr}"
            valid_mask = ~gdf_with_preds[pred_col_name].isna()
            valid_count = valid_mask.sum()
            print(f"We have {valid_count} samples for threshold {thr}")
            valid_masks.append(valid_mask)

        # 逻辑与：所有阈值下都为有效预测点
        robust_mask = np.logical_and.reduce(valid_masks)
        robust_gdf = gdf_with_preds[robust_mask].copy()

        print(f"Robust subset size: {len(robust_gdf)} ({len(robust_gdf)/len(gdf_full):.2%})")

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
        for s in ["validation", "test"]:
            subset = df_metrics[df_metrics["set"] == s]
            if not subset.empty:
                plt.plot(subset["threshold"], subset[metric], marker="o", label=s)
        plt.title(f"{metric} vs Threshold")
        plt.xlabel("Threshold")
        plt.ylabel(metric)
        plt.legend()
        plt.grid(True)
        plt.tight_layout()
        plt.savefig(out_dir / f"{metric}_curve.png", dpi=200)
    
    # ----- evaludate area and consistency-----
    print("Analyze class area...")
    class_areas_by_threshold = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=max_workers) as executor:
        results = executor.map(process_class_area_evaluation, thresholds_flist.items())
        for stats_list in results:
            class_areas_by_threshold.extend(stats_list)
            
    # save area statistics
    df_class_area = pd.DataFrame(class_areas_by_threshold)
    csv_path = out_dir / "threshold_class_areas.csv"
    df_class_area.to_csv(csv_path, index=False)
    print(f"Saved class areas for each threshold → {csv_path}")
    # plot area statistics
    plot_class_stats_by(df_class_area, by="threshold", y="area_ha",class_labels=code2label, title="Class Areas", out_path=out_dir / "threshold_class_areas.png", log_scale=True)
    # plot pixel counts per class
    plot_class_stats_by(df_class_area, by="threshold", y="pixels", class_labels=code2label, title="Class Pixel Counts", ylabel="Pixel count (log scale)", out_path=out_dir / "threshold_class_pixels.png", log_scale=True)
        
    # class consistency evaluation
    print("Analyze class consistency...")
    total_cms = {}
    threshold_pairs = list(itertools.combinations(thresholds, 2))
    worker_func = functools.partial(
        process_class_consistency_evaluation,
        thresholds_flist=thresholds_flist,
        label_map=label_map,
        nodata=nodata,
        out_dir=out_dir
    )
    with concurrent.futures.ProcessPoolExecutor(max_workers=max_workers) as executor:
        results = executor.map(worker_func, threshold_pairs)
        for result in results:
            if result is not None:
                key, value_df = result
                total_cms[key] = value_df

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
        f.write(f"- Test Ratio: {test_size}\n")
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
            
        f.write(f"## Based on Maps\n\n")
        f.write(f"### Class Area Analysis\n\n\n")
        f.write(df_class_area.to_markdown(index=False))
        f.write("\n\n")
        f.write(f"![](./threshold_class_areas.png)\n\n")
        f.write(f"![](./threshold_class_pixels.png)\n\n")
        f.write(f"### Class Consistency Analysis\n\n\n")
        for thr1, thr2 in threshold_pairs:
            df_total_cm = total_cms[(thr1, thr2)]
            f.write(f"#### Threshold: {thr1} v.s. {thr2}\n\n")
            f.write(df_total_cm.to_markdown(index=False))
            f.write("\n\n")
            ppath = f"{thr1}_{thr2}_consistency_matrix.png"
            f.write(f"![{thr1} v.s. {thr2}](./{ppath})\n\n")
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
    parser.add_argument("--test-size", type=float, default=0.3, help="Fraction for test split")
    parser.add_argument("--out", type=Path, default=Path("eval_output"), help="Output directory")
    parser.add_argument("--robust", action="store_true", help="Evaluate also on subset valid across all thresholds")

    args = parser.parse_args()

    legend_df = pd.read_csv(args.legend)
    legend_lst = legend_df.to_dict('records')
    label_map = {
        ele['Label']: ele['Class code'] 
        for ele in legend_lst 
        if ele['Label'].upper() not in ["NO DATA", 'NODATA'] 
    } # ignore nodata code <-> label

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
