import os, glob
import pandas as pd
import geopandas as gpd
import rasterio
import matplotlib.pyplot as plt
from pathlib import Path
from sklearn.metrics import confusion_matrix, classification_report, ConfusionMatrixDisplay
from tqdm import tqdm

###############################################################################
# Methods
###############################################################################

# in grass env
def error_matrix(layers, em_dir, name):
    """Calculate the error matrix between the given layers. 

    Args:
        layers (tuple): a tuple of layer which used as the input to calculate the error matrix
        em_dir (str): path to save the error matrix file.
        name (str): name of the error matrix file
    """   
    from grass.script import parse_command 
    raw_error_matrix=pd.DataFrame(parse_command("r.stats", input=layers, flags='clnN', overwrite=True).keys())
    raw_error_matrix_expand=raw_error_matrix[0].str.split(" ", expand=True)
    raw_error_matrix_expand.columns=['Classification_value', 'Classification_label', 'Reference_value', 'Reference_label', 'Count']
    raw_error_matrix_expand['Count'] = raw_error_matrix_expand['Count'].astype(int)
    # compute error matrix using pivot function of pandas. It creates cross tabulation of our data
    error_matrix1 = raw_error_matrix_expand.pivot(index='Classification_label',columns='Reference_label', values='Count')
    error_matrix1.index.name=name
    
    #some classes might be missing in one or the other dataset while for further computation our matrix has to be squared. To solve this we (reference: Phase1\CINECA_processing_and_data\Static_products_processing\Africa_v2\MOA_compute\Static_EM_calc_MOA.py):
    #extract all index values
    cls_cat=error_matrix1.index.values
    #extract all columns values (classes of existing dataset)
    ref_cat=error_matrix1.columns.values
    #make union of index and column values
    cats=(list(set(ref_cat) | set(cls_cat)))
    #reindex error matrix so that it has missing columns and fill the emtpy cells with 0.00000001
    error_matrix=error_matrix1.reindex(index=cats, columns=cats, fill_value=0.00000001)
  
    # check if the dir exists
    if not os.path.exists(em_dir):
        os.makedirs(em_dir)
        print("created folder:", em_dir)
        
    error_matrix.to_csv(f"{em_dir}{name}.csv")
    
# pure python, no grass
def error_matrix_raw(raster_files, gpkg_path, gpkg_layer, ground_truth_col, legend_path, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    # load legend info
    legend_df = pd.read_csv(legend_path)
    legend_lst = legend_df.to_dict('records')
    label_codes = { int(ele['Class code']): ele['Label'] for ele in legend_lst if ele['Label'].upper() != 'NO DATA'}
    known_labels = sorted(list(label_codes.keys()))
    
    all_y_true = []
    all_y_pred = []
    all_valid_samples = []
    
    for raster_path in tqdm(raster_files, desc="Processing rasters"):
        raster_name = Path(raster_path).stem
        with rasterio.open(raster_path) as src:
            raster_crs = src.crs
            raster_bounds = src.bounds
            nodata = src.nodata

            # read and reproject the sample points
            gdf = gpd.read_file(gpkg_path, layer=gpkg_layer)
            gdf = gdf.to_crs(raster_crs)

            # 过滤落在 raster 范围内的点
            gdf_in_bounds = gdf[
                (gdf.geometry.x >= raster_bounds.left) &
                (gdf.geometry.x <= raster_bounds.right) &
                (gdf.geometry.y >= raster_bounds.bottom) &
                (gdf.geometry.y <= raster_bounds.top)
            ].copy()

            if gdf_in_bounds.empty:
                print(f"[{raster_path}] No valid points inside raster bounds.")
                continue

            # 获取对应像素值
            coords = [(pt.x, pt.y) for pt in gdf_in_bounds.geometry]
            sampled_vals = list(src.sample(coords))
            sampled_vals = [val[0] for val in sampled_vals]

            gdf_in_bounds["raster_val"] = sampled_vals

            # 过滤掉 NODATA 像素
            valid = gdf_in_bounds["raster_val"] != nodata
            valid_gdf = gdf_in_bounds[valid].copy()

            if valid_gdf.empty:
                print(f"[{raster_path}] All points are NODATA.")
                continue
            print(f"[{raster_path}] Valid points: {len(valid_gdf)}")
            
            valid_gdf['raster_name'] = raster_name
            all_valid_samples.append(valid_gdf)

            # 生成混淆矩阵
            y_true = valid_gdf[ground_truth_col].astype(int)
            y_pred = valid_gdf["raster_val"].astype(int)

            labels = set(y_true.unique()) | set(y_pred.unique())
            if len(labels - set(known_labels)) != 0:
                raise Exception(f"[{raster_name}] Unknown labels in {labels}, currently known labels is {known_labels}")

            cm = confusion_matrix(y_true, y_pred, labels=known_labels)

            # 保存结果为 CSV
            cm_df = pd.DataFrame(cm, index=[f"{l}" for l in known_labels], columns=[f"{l}" for l in known_labels])
            cm_df.to_csv(os.path.join(out_dir, f"{raster_name}_confusion_matrix.csv"))
            #print(f"[{raster_name}] Confusion matrix saved.")
            
            # add to all
            all_y_true.extend(y_true)
            all_y_pred.extend(y_pred)
            
    # save all valid sample points
    if all_valid_samples:
        all_samples_gdf = gpd.GeoDataFrame(pd.concat(all_valid_samples, ignore_index=True), crs=all_valid_samples[0].crs)
        all_samples_gdf.to_file(os.path.join(out_dir, "all_valid_samples.gpkg"), driver="GPKG")
        print("[Total] Valid samples saved.")
        
    # save all confusion matrix
    if all_y_true and all_y_pred:
        total_labels = set(all_y_true) | set(all_y_pred)
        if len(total_labels - set(known_labels)) != 0:
            raise Exception(f"[Total] Unknown labels in {total_labels}, currently known labels is {known_labels}")
        total_cm = confusion_matrix(all_y_true, all_y_pred, labels=known_labels)
        print(f"Total Confusion Matrix:\n{total_cm}")
        total_cm_df = pd.DataFrame(
            total_cm,
            index=[f"{l}" for l in known_labels],
            columns=[f"{l}" for l in known_labels]
        )
        total_cm_df.to_csv(os.path.join(out_dir, "total_confusion_matrix.csv"))
            
        pd.DataFrame(
            total_cm,
            index=[label_codes.get(int(l), f"{l}") for l in known_labels],
            columns=[label_codes.get(int(l), f"{l}") for l in known_labels]
        ).to_csv(os.path.join(out_dir, "total_confusion_matrix_with_label.csv"))
        print("[Total] Confusion matrix saved.")
        
        # Classification report
        report = classification_report(all_y_true, all_y_pred, labels=known_labels, target_names=[label_codes.get(int(l), f"{l}") for l in known_labels], zero_division=0)
        print(f"Classification Report:\n{report}")
        with open(os.path.join(out_dir, "classification_report.txt"), 'w') as f:
            f.write(report)
        print("[Total] Classification report saved.")
    else:
        print("No valid data points found for total confusion matrix.")
    
def sum_error_matrix(em_dir, out_path=None, classes_names=None):
    # Overall Error Matrix
    EMs_paths=glob.glob(f"{em_dir}*.csv")
    error_matrix=pd.DataFrame()
    for path in EMs_paths:
        open_em=pd.read_csv(path, index_col=0)
        open_em=open_em.astype(float).round(0)
        print(open_em)
        error_matrix = error_matrix.add(open_em, fill_value=0)

    if out_path:
        error_matrix.to_csv(out_path)
        
    if classes_names:
        error_matrix.columns=error_matrix.columns.astype(float)
        error_matrix=error_matrix.rename(classes_names, axis=1)
        error_matrix=error_matrix.rename(classes_names, axis=0)
        
    error_matrix=error_matrix.sort_index(axis=0)
    error_matrix=error_matrix.sort_index(axis=1)

    return error_matrix


def plot_confusion_matrix(cm, display_labels, title, save_to):
    disp = ConfusionMatrixDisplay(confusion_matrix=cm, 
                              display_labels=display_labels)
    disp.plot(include_values=True, cmap='Blues', xticks_rotation='vertical', values_format='d')
    plt.title(title)
    #plt.tight_layout()
    if save_to:
        plt.savefig(save_to)
        plt.close()
    else:
        plt.show()
        
###############################################################################
# Usage
###############################################################################
def error_matrix_ph1_molca():
    ground_truth_col = "molca_class"
    legend_path = r"D:\CCI_HRLC\Phase1\Processing_and_data\Map_Of_Land_Cover_Agreement_MOLCA\MOLCA_legend.csv"
    def get_raster_files(fpath, id_records_file):
        df = pd.read_csv(id_records_file)
        return [os.path.join(fpath, ele) for ele in df['tile_file_name'].to_list()]
    
    # Africa
    raster_files = get_raster_files(r"D:\CCI_HRLC\Phase1\Processing_and_data\Map_Of_Land_Cover_Agreement_MOLCA\tifs", r"D:\CCI_HRLC\Phase1\Processing_and_data\Map_Of_Land_Cover_Agreement_MOLCA\Africa_tile_ids.csv")
    gpkg_path, gpkg_layer = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\validation\africa_static_area_2019_photointerpreted_UniGE_merged.gpkg", "africa_static_area_2019_photointerpreted_UniGE_merged"
    out_dir = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\validation\Africa"
    error_matrix_raw(raster_files, gpkg_path, gpkg_layer, ground_truth_col, legend_path, out_dir)
    
    # Siberia
    raster_files = get_raster_files(r"D:\CCI_HRLC\Phase1\Processing_and_data\Map_Of_Land_Cover_Agreement_MOLCA\tifs", r"D:\CCI_HRLC\Phase1\Processing_and_data\Map_Of_Land_Cover_Agreement_MOLCA\Siberia_tile_ids.csv")
    gpkg_path, gpkg_layer = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\validation\siberia_static_area_2019_photointerpreted_UniPV_merged.gpkg", "siberia_static_area_2019_photointerpreted_UniPV_merged"
    out_dir = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\validation\Siberia"
    error_matrix_raw(raster_files, gpkg_path, gpkg_layer, ground_truth_col, legend_path, out_dir)
    
    # Amazonia
    raster_files = get_raster_files(r"D:\CCI_HRLC\Phase1\Processing_and_data\Map_Of_Land_Cover_Agreement_MOLCA\tifs", r"D:\CCI_HRLC\Phase1\Processing_and_data\Map_Of_Land_Cover_Agreement_MOLCA\Amazon_tile_ids.csv")
    gpkg_path, gpkg_layer = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\validation\amazonia_static_area_2019_photointerpreted_UniTN_merged.gpkg", "amazonia_static_area_2019_photointerpreted_UniTN_merged"
    out_dir = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\validation\Amazon"
    error_matrix_raw(raster_files, gpkg_path, gpkg_layer, ground_truth_col, legend_path, out_dir)
    
def error_matrix_ph2_molca():
    ground_truth_col = "molca_class"
    legend_path = r"D:\CCI_HRLC\Phase1\Processing_and_data\Map_Of_Land_Cover_Agreement_MOLCA\MOLCA_legend.csv"
    def get_raster_files(fpath):
        return glob.glob(f"{fpath}/MOLCA_*.tif")
    
    # Africa
    #raster_files = get_raster_files(r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCA\Africa_2019\Tiffs")
    #gpkg_path, gpkg_layer = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\validation\africa_static_area_2019_photointerpreted_UniGE_merged.gpkg", "africa_static_area_2019_photointerpreted_UniGE_merged"
    #out_dir = r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCA\Africa_2019\Validation"
    #error_matrix_raw(raster_files, gpkg_path, gpkg_layer, ground_truth_col, legend_path, out_dir)
    
    # Siberia
    raster_files = get_raster_files(r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCA\Siberia_2019\Tiffs")
    gpkg_path, gpkg_layer = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\validation\siberia_static_area_2019_photointerpreted_UniPV_merged.gpkg", "siberia_static_area_2019_photointerpreted_UniPV_merged"
    out_dir = r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCA\Siberia_2019\Validation"
    error_matrix_raw(raster_files, gpkg_path, gpkg_layer, ground_truth_col, legend_path, out_dir)
    
    
if __name__ == '__main__':
    #error_matrix_ph1_molca()
    error_matrix_ph2_molca()