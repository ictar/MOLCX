
import os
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


def OA_PA_UA(error_matrix, ds_name):
    """Calculating the overall Error Matrix, Overall Accuracy, Producer Accuracy and User Accuracy based on the Error Matrix of the single tile. Written based on "CINECA_processing_and_data\\Static_products_processing\\MOLCA_only_Amazon\\Sum_matrices.py" in Phase 1. 

    Args:
        error_matrix (pandas.DataFrame): error matrix
        ds_name (str): name of the dataset/algorithm.
    """    
    
    outs_OA=pd.DataFrame(columns=['OA'])
    outs=pd.DataFrame()
    
    a=np.matrix(error_matrix)

    a_float1=np.nan_to_num(a)

    #substitute 0 with 0.000000001 to avoid problem of "division with 0"
    a_float1[a_float1==0]=0.00000001

    a_float=a_float1

    #compute number of pixels involved into error matrix
    n=len(a_float)*len(np.transpose(a_float))

    #compute sum of all elements in the matrix
    sum_px = round(a_float.sum(),1)

    #normalize the matrix
    a_norm = a_float/sum_px

    #compute sum of the rows
    sum_rows = a_norm.sum(axis=1)

    #compute sum of the columns
    sum_cols= a_norm.sum(axis=0)

    #Compute overall accuracy
    P0 = (np.trace(a_norm))
    outs_OA=outs_OA.append(pd.DataFrame(P0, index=[ds_name], columns=['OA']))

    #Compute producer's accuracy
    #original PA
    #PA1 = np.array(a_norm.diagonal()/sum_cols)
    #PA that takes into consideration that a class is missing in either reference or classified map
    PA1=np.array(a_norm.diagonal()/sum_cols)*np.array(a_float.diagonal()>0.01)
    PA=pd.DataFrame(PA1, columns=error_matrix.columns)
    PA['algorithm_acc_i']=ds_name+'+PA' # algorithm accuracy index
    outs=outs.append(PA.round(2))
        
    #Compute user's accuracy
    #Original UA
    UA1 = np.array(a_norm.diagonal()/np.transpose(sum_rows))
    #UA that takes into consideration that a class might be missing in reference or classified data
    UA1= np.array(a_norm.diagonal()/np.transpose(sum_rows))* np.array(a_float.diagonal()>0.01)
    UA=pd.DataFrame(UA1, columns=error_matrix.columns)
    UA['algorithm_acc_i']=ds_name+'+UA'
    outs=outs.append(UA.round(2))
    outs_OA=outs_OA.round(2)    
    outs=outs.set_index('algorithm_acc_i')
    #print(outs)
    #outs.to_csv(os.path.join(out_dir, "UA_PA.csv"))
    #outs_OA.to_csv(os.path.join(out_dir, "OA.csv"))
    return outs_OA, outs
    

def OA_csv2gpkg(oa_csv, tiles_def, out_name):
    """Convert the OA results from csv format to gpkg format. Writen based on "Phase1\\CINECA_processing_and_data\\Static_products_processing\\Africa_v2\\Final_vector.py"

    Args:
        oa_csv (str): path to the overall accuracy file in csv format
        tiles_def (str): path to the tile definition in gpkg format
        out_name (str): path to the generated oa gpkg file
    """
    df1_wgs84=gpd.read_file(tiles_def)
    df1_wgs84['Name']=df1_wgs84[df1_wgs84.columns[0]].str.split("-", expand=True)[7]
    df1_wgs84=df1_wgs84.drop_duplicates(subset=['Name'])


    OA_results=pd.read_csv(oa_csv)
    OA_results=OA_results.set_index(OA_results.columns[0])
    OA_results=OA_results.T
    OA_results=OA_results.reset_index()
    OA_results['id']=OA_results[OA_results.columns[0]].str.split("_", expand=True)[1]
    OA_results=OA_results.drop(OA_results.columns[0], axis=1)
    #Repeat the same for existing data

    df1_wgs84=df1_wgs84.set_index('Name')
    OA_results=OA_results.set_index('id')
    df_final=df1_wgs84.join(OA_results)
    #df_final=df_final[df_final['OA']>0]
    #store final DataFrame

    df_final.to_file(out_name, layer=os.path.basename(out_name).split('.')[0], driver="GPKG")
    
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
    total_labels = set(y_true) | set(y_pred)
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
    
    y_true = val_valid[sample_col_name].map(label_map).values.astype(int)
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
    val_uniq_classes = val_valid[sample_col_name].value_counts().sort_index(inplace=False).to_dict()
    # for those not in val_uniq_classes, add 0 count
    for cls in label_names:
        if cls not in val_uniq_classes:
            val_uniq_classes[cls] = 0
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