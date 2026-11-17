
import os
import sys
import glob
import pandas as pd
import geopandas as gpd
import numpy as np
import matplotlib.pyplot as plt
import rasterio

from rasterio.coords import BoundingBox
from sklearn.metrics import precision_recall_fscore_support, confusion_matrix, accuracy_score, cohen_kappa_score, classification_report, jaccard_score, matthews_corrcoef, balanced_accuracy_score
from shapely.geometry import box, Point
from typing import Tuple, Dict

from pathlib import Path

sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from utils.str_ops import normalize_label_name

#TOTEST
def OA_PA_UA(error_matrix, ds_name):
    """Calculating the overall Error Matrix, Overall Accuracy, Producer Accuracy and User Accuracy based on the Error Matrix of the single tile.

    Args:
        error_matrix (pandas.DataFrame): error matrix
        ds_name (str): name of the dataset/algorithm.
    """    
    # convert error matrix to array, and handle NaN
    em_arr = np.nan_to_num(error_matrix.values)
    
    # calculate the sum
    total_px = em_arr.sum()
    diag = np.diag(em_arr)
    col_sums, row_sums = em_arr.sum(axis=0), em_arr.sum(axis=1)
    
    # calculate the indices
    # OA = sum_of_diag / total_px
    oa_val = diag.sum() / total_px if total_px > 0 else 0
    
    # PA = diag / col_sums
    pa_vals = np.divide(diag, col_sums, out=np.zeros_like(diag), where=col_sums != 0)
    # UA = diag / row_sums
    ua_vals = np.divide(diag, row_sums, out=np.zeros_like(diag), where=row_sums != 0)

    # construct the output dataframe
    outs_OA = pd.DataFrame({'OA': [round(oa_val, 2)]}, index=[ds_name])
    pa_df = pd.DataFrame([pa_vals], columns=error_matrix.columns)
    pa_df.index = [f"{ds_name}+PA"]
    ua_df = pd.DataFrame([ua_vals], columns=error_matrix.columns)
    ua_df.index = [f"{ds_name}+UA"]
    
    # merge the result
    outs = pd.concat([pa_df, ua_df]).round(2)
    outs.index.name = 'algorithm_acc_i'
    outs = outs.reset_index()
    
    return outs_OA, outs
    

#TOTEST
def OA_csv2gpkg(oa_csv, tiles_def, out_path):
    """Convert the OA results from csv format to gpkg format."

    Args:
        oa_csv (str): path to the overall accuracy file in csv format
        tiles_def (str): path to the tile definition in gpkg format
        out_path (str): path to the generated oa gpkg file
    """
    out_path = Path(out_path)
    # Load tile
    df_wgs84=gpd.read_file(tiles_def)
    df_wgs84['Name']=df_wgs84[df_wgs84.columns[0]].str.split("-", expand=True)[7].astype(str)
    df_wgs84=df_wgs84.drop_duplicates(subset=['Name']).set_index('Name')

    # load OA
    df_oa=pd.read_csv(oa_csv)
    df_oa=df_oa.set_index(df_oa.columns[0]).T.reset_index()
    # extract ID and set it to index
    df_oa['id']=df_oa[df_oa.columns[0]].str.split("_", expand=True)[1].astype(str)
    df_oa=df_oa.drop(df_oa.columns[0], axis=1).set_index('id')
    #Repeat the same for existing data

    # merge and save
    df_final=df_wgs84.join(df_oa)
    #df_final=df_final[df_final['OA']>0]
    #store final DataFrame
    if not df_final.empty:
        df_final.to_file(out_path, layer=out_path.stem, driver="GPKG")
        print(f"Success: {out_path} created with {len(df_final)} tiles.")
    else:
        print("Warning: No matching ID found between CSV and GPKG!")
    
def metrics_from_confusion_matrix(cm):
    """The scalar metrics of calculate_comprehensive_metrics (except mIoU) from a confusion matrix with
    rows = ground truth (y_true) and columns = prediction (y_pred), same classes in the same order; equal to the
    sklearn values on the pixels the matrix counts. Used where only the matrices are available, e.g. for a subset
    of pixels obtained as the difference of two matrices.

    Returns {Overall_Accuracy, Kappa, Balanced_Accuracy, MCC, Pontius_Quantity_Disagreement,
    Pontius_Allocation_Disagreement}; NaN for every metric when the matrix is empty."""
    cm = np.asarray(cm, dtype=float)
    n = cm.sum()
    names = ['Overall_Accuracy', 'Kappa', 'Balanced_Accuracy', 'MCC',
             'Pontius_Quantity_Disagreement', 'Pontius_Allocation_Disagreement']
    if n <= 0:
        return {k: float('nan') for k in names}
    true_k, pred_k, correct = cm.sum(axis=1), cm.sum(axis=0), np.trace(cm)
    oa = correct / n
    pe = float(np.sum(true_k * pred_k)) / n ** 2
    kappa = (oa - pe) / (1 - pe) if pe != 1 else (1.0 if oa == 1 else 0.0)
    present = true_k > 0  # sklearn: mean recall over the classes present in y_true
    balanced = float(np.mean(np.diag(cm)[present] / true_k[present]))
    cov_ytyp = correct * n - np.sum(true_k * pred_k)
    cov_ypyp = n ** 2 - np.sum(pred_k ** 2)
    cov_ytyt = n ** 2 - np.sum(true_k ** 2)
    mcc = cov_ytyp / np.sqrt(cov_ytyt * cov_ypyp) if cov_ytyt * cov_ypyp > 0 else 0.0
    quantity = float(np.sum(np.abs(pred_k - true_k))) / n / 2
    return dict(zip(names, [float(oa), float(kappa), balanced, float(mcc), quantity, float(1 - oa - quantity)]))


def calculate_comprehensive_metrics(y_true, y_pred, labels, label_names, out_dir, save_prefix=""):
    """
    Calculate all indices using ground truth and prediction：IoU, MCC, Balanced Accuracy, Pontius Disagreement
    
    Args:
        y_true (np.ndarray): ground truth labels
        y_pred (np.ndarray): predicted labels
        labels (list): list of label codes
        label_names (list): list of label names corresponding to the codes
        out_dir (Path): directory to save the metrics CSV files
    Returns:
        cm (np.ndarray): confusion matrix
    """
    # Check labels
    total_labels = set(np.unique(y_true)) | set(np.unique(y_pred))
    if len(total_labels - set(labels)) != 0:
        raise Exception(f"[Total] Unknown labels in {total_labels}, currently known labels is {labels}")
    
    # Use for storing all metrics in a structured way
    metrics = {}
    
    # =========================================================
    # 1. Basic Metrics (OA & Kappa)
    # =========================================================
    oa = accuracy_score(y_true, y_pred)
    kappa = cohen_kappa_score(y_true, y_pred)
    
    #  save to metrics dict
    metrics['Overall_Accuracy'] = oa
    metrics['Kappa'] = kappa
    
    print(f"Overall Accuracy: {oa:.4f}")
    print(f"Cohen's Kappa:    {kappa:.4f}")
    
    # =========================================================
    # 2. Confusion Matrix
    # =========================================================
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    
    # save confusion matrix as CSV
    cm_df = pd.DataFrame(cm, index=label_names, columns=label_names)
    cm_df.to_csv(out_dir / f"{save_prefix}confusion_matrix.csv")
    print("Confusion matrix saved.")

    # =========================================================
    # 3. Classification Report (PA/UA/F1)
    # =========================================================
    report_dict = classification_report(
        y_true, y_pred, 
        labels=labels, 
        target_names=label_names,
        zero_division=0,
        output_dict=True
    )
    
    # Transform the report dict into a DataFrame for better formatting and saving
    report_df = pd.DataFrame(report_dict).transpose()
    
    # Remove the rows for 'accuracy', 'macro avg', and 'weighted avg' if they exist, since they are not per-class metrics
    drop_rows = ['accuracy', 'macro avg', 'weighted avg']
    report_df = report_df.drop([r for r in drop_rows if r in report_df.index], errors='ignore')
    
    # Rename columns for clarity
    report_df.rename(columns={'precision': 'UA', 'recall': 'PA', 'f1-score': 'F1', 'support': 'Support'}, inplace=True)
    
    # Format Support
    report_df = report_df[['PA', 'UA', 'F1', 'Support']]
    if 'Support' in report_df.columns:
        report_df['Support'] = report_df['Support'].astype(int)
        
    report_df.to_csv(out_dir / f"{save_prefix}classification_report.csv", index=True, index_label="Class")
    print(f"[{save_prefix}] Classification report saved.")
    
    # =========================================================
    # 4. Advanced Metrics
    # =========================================================
    # Balanced Accuracy
    metrics['Balanced_Accuracy'] = balanced_accuracy_score(y_true, y_pred)
    
    # MCC
    # Reference: https://scikit-learn.org/stable/modules/generated/sklearn.metrics.matthews_corrcoef.html
    metrics['MCC'] = matthews_corrcoef(y_true, y_pred)
    
    # Mean IoU (mIoU)
    metrics['mIoU'] = jaccard_score(y_true, y_pred, labels=labels, average='macro', zero_division=0)
    
    # Per-class IoU
    class_iou = jaccard_score(y_true, y_pred, labels=labels, average=None, zero_division=0)
    pd.DataFrame({'Class': label_names, 'IoU': class_iou}).to_csv(out_dir / f"{save_prefix}class_iou.csv", index=False)
    
    # Pontius Disagreement Analysis
    total_samples = np.sum(cm)
    
    if total_samples > 0:
        prop_matrix = cm / total_samples
        prop_pred = np.sum(prop_matrix, axis=0)
        prop_true = np.sum(prop_matrix, axis=1)
        oa_calc = np.trace(prop_matrix)
        total_disagreement = 1 - oa_calc
        
        quantity_disagreement = np.sum(np.abs(prop_pred - prop_true)) / 2
        allocation_disagreement = total_disagreement - quantity_disagreement
        
        metrics['Pontius_Quantity_Disagreement'] = quantity_disagreement
        metrics['Pontius_Allocation_Disagreement'] = allocation_disagreement
    else:
        metrics['Pontius_Quantity_Disagreement'] = 0.0
        metrics['Pontius_Allocation_Disagreement'] = 0.0

    # =========================================================
    # 5. Save ALL Scalar Metrics
    # =========================================================
    print(f"\n[{save_prefix}] All Metrics Summary")
    for k, v in metrics.items():
        print(f"{k:<35}: {v:.4f}")
        
    pd.DataFrame(list(metrics.items()), columns=['Metric', 'Value']).to_csv(out_dir / f"{save_prefix}all_metrics_summary.csv", index=False)
    
    return cm, metrics
    
    
###############################################################################
# Indices generated based on sample points
############################################################################### 
def sample_points_from_tile(gdf: gpd.GeoDataFrame, ds: rasterio.DatasetReader, nodata) -> np.ndarray:
    coords = [(geom.x, geom.y) for geom in gdf.geometry]
    vals = list(ds.sample(coords))  # returns list of arrays shape (1,)
    vals = np.array([v[0] for v in vals], dtype='float32')
    vals[vals == nodata] = np.nan
    return vals


def assign_predictions_v1(gdf: gpd.GeoDataFrame, tile_index: Dict[str, Tuple[BoundingBox, rasterio.DatasetReader]], nodata):
    """Mutate gdf to add column 'pred' by checking each tile that covers the point."""
    preds = np.full(len(gdf), np.nan)
    for _, (bounds, ds) in tile_index.items():
        # check: align CRS
        if gdf.crs != ds.crs:
            gdf = gdf.to_crs(ds.crs)
            
        #print(gdf.crs, ds.crs)  # 确保一致
        #print(ds.bounds)        # 检查 tile 边界
        #print(ds.res)           # 分辨率
        #print(ds.nodata, nodata)        # 检查是否有 NODATA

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
    #print(gdf[['land_cover_label', "land_cover", "pred"]].head())       # 看几何坐标是否合理
    return gdf
  
def prf_metrics(y_true, y_pred, labels):
    """Calculate precision, recall, f1-score, overall accuracy.
    Args:
        y_true (np.ndarray): ground truth labels
        y_pred (np.ndarray): predicted labels
        labels (list): list of label codes
    Returns:
        prec (np.ndarray): precision for each class
        rec (np.ndarray): recall for each class
        f1 (np.ndarray): f1-score for each class
        oa (float): overall accuracy
    """
    prec, rec, f1, support = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0, average=None)
    oa = accuracy_score(y_true, y_pred)
    kappa = cohen_kappa_score(y_true, y_pred, labels=labels)
    return prec, rec, f1, support, oa, kappa




def assign_predictions_v2(gdf: gpd.GeoDataFrame, tile_index: dict, nodata, pred_col_name="pred"):
    """
    Mutate gdf to add column 'pred' by checking each tile that covers the point.
    Args:
        gdf (GeoDataFrame): point geometries with CRS
        tile_index (dict): {tile_path: (BoundingBox, rasterio.DatasetReader)}
        nodata: nodata value in the raster
    Returns:
        GeoDataFrame with new column 'pred'
    """
    gdf = gdf.copy()
    # if the prediction column already exists, used the existing one, that is useful when assigning multiple times
    if pred_col_name in gdf.columns:
        preds = gdf[pred_col_name].to_numpy()
    else:
        preds = np.full(len(gdf), np.nan)

    for tile_path, (bounds, ds) in tile_index.items():
        # 保证 CRS 一致
        if gdf.crs != ds.crs:
            gdf_in_ds_crs = gdf.to_crs(ds.crs)
        else:
            gdf_in_ds_crs = gdf

        bbox = box(*bounds)
        possible_idx = list(gdf_in_ds_crs.sindex.intersection(bbox.bounds))
        if not possible_idx:
            continue

        subset = gdf_in_ds_crs.iloc[possible_idx]
        subset = subset[subset.intersects(bbox)]
        if subset.empty:
            continue

        preds_subset = sample_points_from_tile(subset, ds, nodata)
        #print(f"[DEBUG] Processing tile {os.path.basename(tile_path)}: {len(subset)} points sampled.")

        subset_indices = subset.index.to_numpy()  # 保持原索引
        for i, idx in enumerate(subset_indices):
            if np.isnan(preds[idx]) and not np.isnan(preds_subset[i]):
                preds[idx] = preds_subset[i]

    gdf[pred_col_name] = preds
    return gdf
 
assign_predictions = assign_predictions_v2  # use v2 as default

def map_labels_to_codes(labels: pd.Series, label_map: dict) -> pd.Series:
    """
    Map reference class names to legend codes, tolerating underscores/spaces/hyphens and case.
    Raises instead of silently producing invalid codes: an unmatched label would otherwise count
    as an error in OA while being dropped from Kappa and the per-class metrics.
    """
    normalized_map = {}
    for name, code in label_map.items():
        key = normalize_label_name(name)
        if key in normalized_map and normalized_map[key] != code:
            raise ValueError(f"Legend names collide after normalisation: '{name}' -> '{key}'")
        normalized_map[key] = code

    codes = labels.map(lambda s: normalized_map.get(normalize_label_name(s)))
    unmatched = labels[codes.isna()]
    if not unmatched.empty:
        counts = unmatched.value_counts(dropna=False).to_dict()
        raise ValueError(f"Reference labels not in the legend: {counts}. Legend names: {list(label_map)}")
    return codes.astype(int)


def evaluate_based_samples(sample_df, sample_col_name, tile_index, label_map, nodata, out_path=None, pred_col_name="pred"):
    # assign predictions only if tile_index is provided
    if tile_index:
        sample_df = assign_predictions(sample_df, tile_index, nodata)
    val_valid = sample_df.dropna(subset=[pred_col_name])
    print(f"{len(val_valid)} valid points among {len(sample_df)} in prediction column {pred_col_name}")
    # valid point coverage ratio
    cover_ratio_val = len(val_valid) / len(sample_df)
    if out_path:
        val_valid.to_file(out_path, driver="GeoJSON")
        print(f"Save valid points to {out_path}")
    
    true_codes = map_labels_to_codes(val_valid[sample_col_name], label_map)
    y_true = true_codes.values
    y_pred = val_valid[pred_col_name].values
    label_codes = sorted(list(label_map.values())) # class codes
    label_names = []
    for code in label_codes:
        for name, c in label_map.items():
            if c == code:
                label_names.append(name)
                break
    print(f"Label codes: {label_codes}\nLabel names: {label_names}")

    # valid point statistics
    # count per legend name (not per raw spelling), so NumSamples_* columns match the legend
    code_counts = true_codes.value_counts().to_dict()
    val_uniq_classes = {name: int(code_counts.get(code, 0)) for code, name in zip(label_codes, label_names)}
    #plot_sample_points_hist(val_valid, sample_col_name, out_path.parent /f"{out_path.stem}_validpoints_hist.png")

    prec, rec, f1, support, oa, kappa = prf_metrics(
        y_true,
        y_pred,
        labels=label_codes,
    )
    # confusion matrix
    cm = confusion_matrix(
            y_true,
            y_pred,
            labels=label_codes,
        )
    cls_report = classification_report(
            y_true,
            y_pred,
            labels=label_codes,
            target_names=label_names,
            output_dict=True,
            zero_division=0,
        )
    return {
        "supports": len(val_valid),
        "coverage": cover_ratio_val,
        "overall_acc": oa,
        "Kappa": kappa,
        "confusion_matrix": cm.tolist(),
        "confusion_matrix_array": cm,
        "classification_report": cls_report,
        **{f"NumSamples_{cls}": value for cls, value in val_uniq_classes.items()},
        **{f"Prec_{cls}": prec_i for cls, prec_i in zip(label_names, prec)}, # UA
        **{f"Rec_{cls}": rec_i for cls, rec_i in zip(label_names, rec)}, # PA
        **{f"F1_{cls}": f1_i for cls, f1_i in zip(label_names, f1)},
        **{f'Support_{cls}': sup_i for cls, sup_i in zip(label_names, support)},
    } 