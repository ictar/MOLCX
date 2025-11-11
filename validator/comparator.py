import os, glob
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from shapely.geometry import box, Point
from sklearn.metrics import confusion_matrix, accuracy_score, f1_score, classification_report

from tqdm import tqdm

def compare_rasters_on_common_points(raster_files, gpkg_path,
    gpkg_layer, ground_truth_col_name, output_csv="compare_results.csv"):
    # Load ground truth points
    gdf = gpd.read_file(gpkg_path, layer=gpkg_layer)
    gdf = gdf.dropna(subset=[ground_truth_col_name])
    gdf = gdf[gdf.geometry.type == 'Point']

    point_values = {}

    for raster_path in tqdm(raster_files, desc="Processing rasters"):
        with rasterio.open(raster_path) as src:
            raster_crs = src.crs
            # reproject points to raster CRS
            gdf_proj = gdf.to_crs(raster_crs)
            # get sample value in raster
            coords = [(geom.x, geom.y) for geom in gdf_proj.geometry]
            sampled_vals = []
            for coord in coords:
                try:
                    val = list(src.sample([coord]))[0][0]
                    if src.nodata is not None and val == src.nodata:
                        sampled_vals.append(np.nan)
                    else:
                        sampled_vals.append(val)
                except Exception:
                    sampled_vals.append(np.nan)
            # save value and add to point_values
            gdf_proj[f"value_{os.path.basename(raster_path)}"] = sampled_vals
            valid_mask = ~np.isnan(sampled_vals)
            if valid_mask.sum() == 0:
                print(f"Skipping {raster_path}: no valid points.")
                continue
            point_values[os.path.basename(raster_path)] = pd.Series(sampled_vals, index=gdf.index)
    # Find common valid points for all input rasters
    valid_idx = set(gdf.index)
    for v in point_values.values():
        valid_idx &= set(v[~v.isna()].index)
    if len(valid_idx) == 0:
        print("No common valid points among rasters and samples.")
        return
    
    valid_idx = sorted(list(valid_idx))
    gt_labels = gdf.loc[valid_idx, ground_truth_col_name]

    # evaluate each raster using the common points
    results = []
    for name, pred_series in point_values.items():
        preds = pred_series.loc[valid_idx].astype(int)
        gts = gt_labels.astype(int)

        acc = accuracy_score(gts, preds)
        f1 = f1_score(gts, preds, average="weighted")
        cm = confusion_matrix(gts, preds)
        report = classification_report(gts, preds, output_dict=True, zero_division=0)

        results.append({
            "point_file": gpkg_path,
            "raster_file": name,
            "confusion_matrix": cm.tolist(),
            "accuracy": acc,
            "f1_score": f1,
            "support": len(gts),
            "macro_avg_precision": report["macro avg"]["precision"],
            "macro_avg_recall": report["macro avg"]["recall"],
            "macro_avg_f1": report["macro avg"]["f1-score"],
            "weighted_avg_precision": report["weighted avg"]["precision"],
            "weighted_avg_recall": report["weighted avg"]["recall"],
            "weighted_avg_f1": report["weighted avg"]["f1-score"],
        })

    # Save to CSV
    df_out = pd.DataFrame(results)
    df_out.to_csv(output_csv, index=False)
    print(f"Saved comparison results to {output_csv}")
    return results
    

def calc_consistency_matrix(raster_files1, raster_files2, labels, nodata=None, normalize=False):
    """
    Calculates the class consistency matrix (confusion matrix) of the raster classification results corresponding to two thresholds.
    
    Parameters:
      raster_files1 (list of str): raster file paths for the first threshold.
      raster_files2 (list of str): raster file paths for the second threshold.
      labels (list of int): list of class labels.
      nodata (int/float, optional): no data value to be ignored in the rasters.
      normalize (bool): If it is True, returns the normalized probability matrix (row-normalized, sum to 1).

    Returns:
      numpy.ndarray: class consistency matrix, shape (num_labels, num_labels).
    """

    assert len(raster_files1) == len(raster_files2), f"The number of raster files for the two thresholds must be the same. Got {len(raster_files1)} and {len(raster_files2)}."

    total_cm = np.zeros((len(labels), len(labels)), dtype=np.int64)

    for file1, file2 in zip(raster_files1, raster_files2):
        with rasterio.open(file1) as src1, rasterio.open(file2) as src2:
            arr1 = src1.read(1)
            arr2 = src2.read(1)

            # filter nodata values
            if nodata is not None:
                mask_valid = (arr1 != nodata) & (arr2 != nodata)
                arr1_valid = arr1[mask_valid]
                arr2_valid = arr2[mask_valid]
            else:
                arr1_valid = arr1.flatten()
                arr2_valid = arr2.flatten()

            # make sure both arrays have the same length
            min_len = min(len(arr1_valid), len(arr2_valid))
            arr1_valid = arr1_valid[:min_len]
            arr2_valid = arr2_valid[:min_len]

            # calculate confusion matrix for this pair of rasters
            cm = confusion_matrix(arr1_valid, arr2_valid, labels=labels)
            total_cm += cm

    if normalize:
        # normalize the confusion matrix row-wise
        row_sums = total_cm.sum(axis=1, keepdims=True)
        with np.errstate(divide='ignore', invalid='ignore'):
            total_cm = np.divide(total_cm, row_sums, where=row_sums != 0)
        total_cm = np.nan_to_num(total_cm)
        
    return total_cm

import matplotlib.pyplot as plt
import seaborn as sns

def plot_consistency_matrix(cm, labels, xlabel, ylabel, title="Class Consistency Matrix", cmap="Blues", out_path=None):
    """
    绘制类别一致性矩阵（混淆矩阵）热力图。
    
    参数：
      cm (numpy.ndarray): 混淆矩阵，形状 (num_labels, num_labels)。
      labels (list of str): 类别标签名称列表。
      title (str): 图标题。
      cmap (str): 颜色映射方案。
      out_path (str or Path, optional): 如果提供，则保存图片到此路径。
    """
    plt.figure(figsize=(8, 6))
    sns.heatmap(cm, annot=True, cmap=cmap, xticklabels=labels, yticklabels=labels)
    plt.xlabel(xlabel)
    plt.ylabel(ylabel)
    plt.title(title)
    plt.tight_layout()
    
    if out_path:
        plt.savefig(out_path, dpi=200)
    else: plt.show()


if __name__ == '__main__':
    gpkg_path = r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\Validation\africa_static_area_2019_photointerpreted_UniGE_with_molca_ph1.gpkg"
    gpkg_layer = 'africa_static_area_2019_photointerpreted_UniGE_with_molca'
    ground_truth_col_name = "molca_code"

    tids = ['36PTQ', '36NYP', '36NXP', '35PRS', '37PES', '37PHL', '37PGN', '36PVB', '36NZL']
    ph1_raster_dir = r"D:\CCI_HRLC\Phase1\Processing_and_data\Map_Of_Land_Cover_Agreement_MOLCA\tifs"
    ph2_raster_dir = r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Cycle1_processing\MOLCA_Africa_2019\Results\Stats.paral.pro.all"
    
    # Exp0: Validate ph2 only
    for tid in tids:
        raster_files = [os.path.join(ph2_raster_dir, f"MOLCA_{tid}_F.tif")]
        output_csv = os.path.join(ph2_raster_dir, f"{tid}_validation_ph2_results.csv")
        compare_rasters_on_common_points(raster_files, gpkg_path,
            gpkg_layer, ground_truth_col_name, output_csv)
    # Exp1: compare ph1 and ph2
    for tid in tids:
        raster_files = [os.path.join(ph1_raster_dir, f"MOLCA_{tid}_v1.tif"), os.path.join(ph2_raster_dir, f"MOLCA_{tid}_F.tif")]
        output_csv = os.path.join(ph2_raster_dir, f"{tid}_compare_ph1_ph2_results.csv")
        compare_rasters_on_common_points(raster_files, gpkg_path,
            gpkg_layer, ground_truth_col_name, output_csv)
    # Exp2: compare MOLCA and EDs
    for tid in tids:
        raster_files = glob.glob(os.path.join(ph2_raster_dir, f"*{tid}*.tif"))
        output_csv = os.path.join(ph2_raster_dir, f"{tid}_compare_molca_EDs_results.csv")
        compare_rasters_on_common_points(raster_files, gpkg_path,
            gpkg_layer, ground_truth_col_name, output_csv)
    
    