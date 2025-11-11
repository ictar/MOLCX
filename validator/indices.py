
import os
import glob
import pandas as pd
import geopandas as gpd
import numpy as np
import matplotlib.pyplot as plt
import rasterio

from rasterio.coords import BoundingBox
from sklearn.metrics import precision_recall_fscore_support, confusion_matrix, accuracy_score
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
    prec, rec, f1, _ = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0, average=None)
    oa = accuracy_score(y_true, y_pred)
    return prec, rec, f1, oa

def plot_sample_points_hist(sample_df, sample_col_name, out_path=None):
    #print(sample_df[sample_col_name])
    ax = sample_df[sample_col_name].hist(bins=30, color='skyblue', edgecolor='black', grid=True)
    ax.set_title(f"Value Distribution of Sample Points (total={len(sample_df)})")
    ax.set_xlabel("Value")
    ax.set_ylabel("Count")
    if out_path:
        plt.savefig(out_path, dpi=300)
        print(f"Saved to {out_path}")
    else:
        plt.show()


def assign_predictions_v2(gdf: gpd.GeoDataFrame, tile_index: dict, nodata):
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

        subset_indices = subset.index.to_numpy()  # 保持原索引
        for i, idx in enumerate(subset_indices):
            if np.isnan(preds[idx]) and not np.isnan(preds_subset[i]):
                preds[idx] = preds_subset[i]

    gdf["pred"] = preds
    return gdf
 
assign_predictions = assign_predictions_v2  # use v2 as default

def evaluate_based_samples(sample_df, sample_col_name, tile_index, label_map, nodata, out_path=None):
    sample_df = assign_predictions(sample_df, tile_index, nodata)
    val_valid = sample_df.dropna(subset=["pred"])
    # valid point coverage ratio
    cover_ratio_val = len(val_valid) / len(sample_df)
    if out_path: sample_df.to_file(out_path, driver="GeoJSON")
    
    # valid point statistics
    #plot_sample_points_hist(val_valid, sample_col_name, out_path.parent /f"{out_path.stem}_validpoints_hist.png")

    label_codes = list(label_map.values())
    prec, rec, f1, oa = prf_metrics(
        val_valid[sample_col_name].map(label_map).values.astype(int),
        val_valid["pred"].values.astype(int),
        labels=label_codes,
    ) 
    
    return {
        "supports": len(val_valid),
        "coverage": cover_ratio_val,
        "overall_acc": oa,
        **{f"Prec_{cls}": prec_i for cls, prec_i in zip(label_map.keys(), prec)},
        **{f"Rec_{cls}": rec_i for cls, rec_i in zip(label_map.keys(), rec)},
        **{f"F1_{cls}": f1_i for cls, f1_i in zip(label_map.keys(), f1)},
    } 