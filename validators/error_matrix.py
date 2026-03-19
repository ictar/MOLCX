import os, sys, glob
import pandas as pd
import geopandas as gpd
import rasterio
import argparse

from pathlib import Path
current_dir = Path(__file__).resolve().parent

# Add it to sys.path if it's not already there
if str(current_dir) not in sys.path:
    sys.path.insert(0, str(current_dir))
#print(f"Current sys.path: {sys.path}")
import matplotlib.pyplot as plt
from sklearn.metrics import confusion_matrix, ConfusionMatrixDisplay
from tqdm import tqdm

from sample_analysis import plot_spatial_distribution, calculate_class_distribution, plot_sample_points_hist
from indices import calculate_comprehensive_metrics

###############################################################################
# Utilities
###############################################################################

def sum_error_matrix(em_dir, out_path=None, classes_names=None):
    # Overall Error Matrix
    EMs_paths=glob.glob(os.path.join(em_dir, "*.csv"))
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
    fig, ax = plt.subplots(figsize=(12, 10))
    disp = ConfusionMatrixDisplay(confusion_matrix=cm, 
                              display_labels=display_labels)
    disp.plot(include_values=True, cmap='Blues', xticks_rotation='vertical', values_format='d', ax=ax)
    plt.title(title)
    #plt.tight_layout()
    if save_to:
        plt.savefig(save_to, dpi=300, bbox_inches='tight')
        plt.close(fig)
    else:
        plt.show()


def analyze_samples_with_predictions(region_name, sample_path, layer_name, ground_truth_col, pred_col, label_codes, legend_path, out_dir: Path):
    print("Analyzing all valid sample points with predictions...")
    known_labels = sorted(list(label_codes.keys()))
    gdf = gpd.read_file(sample_path)
    calculate_class_distribution(gdf, ground_truth_col, label_codes=label_codes).to_csv(out_dir / "class_distribution.csv", index=False)
    print("[All Samples] Class distribution saved to CSV.")
    plot_sample_points_hist(
        gdf, sample_col_name=ground_truth_col, 
        out_path=out_dir / "class_distribution_hist.png"
    )
    
    # Plot spatial distribution of all valid sample points
    plot_spatial_distribution(region_name, legend_path=legend_path, gpkg_path=sample_path, layer_name=layer_name, class_col=ground_truth_col, out_path=out_dir/"spatial_distribution.png")
        
        
    # Total Confusion Matrix & Report
    if not gdf.empty:
        all_y_true = gdf[ground_truth_col].tolist()
        all_y_pred = gdf[pred_col].tolist()
        
        display_labels = [label_codes.get(int(l), str(l)) for l in known_labels]
        total_cm, metrics = calculate_comprehensive_metrics(
            y_true=all_y_true, 
            y_pred=all_y_pred, 
            labels=known_labels, 
            label_names=display_labels, 
            out_dir=out_dir,
            save_prefix="total_"
        )
        oa_val = metrics.get('Overall_Accuracy', 0)
        kappa_val = metrics.get('Kappa', 0)
        # plotted CM
        plot_confusion_matrix(
            total_cm, display_labels=display_labels, 
            title=f"Confusion Matrix ({region_name}, N={len(all_y_true)}, OA={oa_val:.2%}, Kappa={kappa_val:.2f})", 
            save_to=out_dir / "total_confusion_matrix.png")
        
        print(f"[Total] Analysis complete. Check {out_dir}/all_metrics_summary.csv for full results.")
    else:
        print("No valid data points found for total confusion matrix.")
        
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
def error_matrix_raw(region_name,raster_files, gpkg_path, gpkg_layer, ground_truth_col, legend_path, out_dir):
    if not isinstance(out_dir, Path):
        out_dir = Path(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    # load legend info
    legend_df = pd.read_csv(legend_path)
    legend_lst = legend_df.to_dict('records')
    # Ensure keys are integers for robust mapping
    label_codes = { int(ele['Class code']): ele['Label'] for ele in legend_lst if ele['Label'].upper() != 'NO DATA'}
    known_labels = sorted(list(label_codes.keys()))
    
    # Load GPKG once outside the loop
    print("Loading ground truth points...")
    gdf_master = gpd.read_file(gpkg_path, layer=gpkg_layer)
    
    # Check if ground truth column exists
    if ground_truth_col not in gdf_master.columns:
        raise ValueError(f"Column '{ground_truth_col}' not found in GeoPackage.")
    
    all_valid_samples = [] # Will store points in a common CRS (e.g., EPSG:4326)
    
    for raster_path in tqdm(raster_files, desc="Processing rasters"):
        raster_name = Path(raster_path).stem
        try:
            with rasterio.open(raster_path) as src:
                raster_crs = src.crs
                raster_bounds = src.bounds
                nodata = src.nodata

                # Reproject points to match current raster CRS
                # (Doing this in memory is faster than re-reading from disk)
                if gdf_master.crs != raster_crs:
                    gdf_current = gdf_master.to_crs(raster_crs).copy()
                else:
                    gdf_current = gdf_master.copy()
                    
                # Filter points within raster bounds (Spatial Indexing usually faster, but boolean mask is ok for points)
                # If you have a spatial index, you could do a bounding box query first to get candidate points, 
                # then filter those candidates with the boolean mask. 
                # But since we just reprojected, let's keep it simple with the boolean mask for now.
                mask = (
                    (gdf_current.geometry.x >= raster_bounds.left) &
                    (gdf_current.geometry.x <= raster_bounds.right) &
                    (gdf_current.geometry.y >= raster_bounds.bottom) &
                    (gdf_current.geometry.y <= raster_bounds.top)
                )
                gdf_in_bounds = gdf_current[mask].copy()

                if gdf_in_bounds.empty:
                    #print(f"[{raster_path}] No valid points inside raster bounds.")
                    continue

                # Obtain corresponding pixel values
                coords = [(pt.x, pt.y) for pt in gdf_in_bounds.geometry]
                sampled_vals = [val[0] for val in src.sample(coords)]
                gdf_in_bounds["raster_val"] = sampled_vals

                # Filter NODATA pixels
                # Handle cases where nodata might be None or NaN
                if nodata is not None:
                    valid_gdf = gdf_in_bounds[gdf_in_bounds["raster_val"] != nodata].copy()
                else:
                    valid_gdf = gdf_in_bounds.copy() # Assume all are valid if no nodata defined

                if valid_gdf.empty:
                    #print(f"[{raster_path}] All points are NODATA.")
                    continue
                
                print(f"[{raster_path}] Valid points: {len(valid_gdf)}| sample origin crs: {gdf_master.crs} | sample reproj crs: {gdf_in_bounds.crs} | raster crs: {raster_crs}")
                
                valid_gdf['raster_name'] = raster_name
                
                # Reproject back to a common CRS (e.g., EPSG:4326) for final accumulation
                all_valid_samples.append(valid_gdf.to_crs("EPSG:4326"))

                # Calculate confusion matrix
                y_true = valid_gdf[ground_truth_col].astype(int)
                y_pred = valid_gdf["raster_val"].astype(int)

                # Validation
                labels_present = set(y_true.unique()) | set(y_pred.unique())
                unknown = labels_present - set(known_labels)
                if unknown:
                    raise ValueError(f"[{raster_name}] Found unknown labels: {unknown}. Known: {known_labels}")

                cm = confusion_matrix(y_true, y_pred, labels=known_labels)

                # Save to CSV (one per raster)
                cm_df = pd.DataFrame(cm, index=[str(l) for l in known_labels], columns=[str(l) for l in known_labels])
                cm_df.to_csv(os.path.join(out_dir, f"{raster_name}_confusion_matrix.csv"))
                
        except Exception as e:
            print(f"Error processing {raster_name}: {e}")
            continue
        
    # Handle all valid sample points (analyze and save)
    if all_valid_samples:
        all_valid_sample_path = out_dir / "all_valid_samples.gpkg"
        print("Saving aggregated samples...")
        # Concatenate and explicit CRS
        all_samples_gdf = gpd.GeoDataFrame(pd.concat(all_valid_samples, ignore_index=True), crs="EPSG:4326")
        
        # save to GPKG
        all_samples_gdf.to_file(all_valid_sample_path, driver="GPKG")
        # Analyze with predictions
        analyze_samples_with_predictions(region_name=region_name, sample_path=all_valid_sample_path, layer_name="all_valid_samples", ground_truth_col=ground_truth_col, pred_col="raster_val", label_codes=label_codes, legend_path=legend_path,out_dir=out_dir)
    else:
        print("No valid sample points found across all rasters.")
        
        
    
   
###############################################################################
# Usage
###############################################################################
def error_matrix_ph1_molca(region_name, raster_path, raster_id_records_file_path, sample_gpkg_path, sample_gpkg_layer, out_dir, legend_path, ground_truth_col = "molca_class"):
    
    def get_raster_files(fpath, id_records_file):
        df = pd.read_csv(id_records_file)
        return [os.path.join(fpath, ele) for ele in df['tile_file_name'].to_list()]
    
    # Africa
    #raster_files = get_raster_files(r"D:\CCI_HRLC\Phase1\Processing_and_data\Map_Of_Land_Cover_Agreement_MOLCA\tifs", r"D:\CCI_HRLC\Phase1\Processing_and_data\Map_Of_Land_Cover_Agreement_MOLCA\Africa_tile_ids.csv")
    #gpkg_path, gpkg_layer = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\validation\africa_static_area_2019_photointerpreted_UniGE_merged.gpkg", "africa_static_area_2019_photointerpreted_UniGE_merged"
    #out_dir = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\validation\Africa"
    #error_matrix_raw(raster_files, gpkg_path, gpkg_layer, ground_truth_col, legend_path, out_dir)
    
    # Siberia
    #raster_files = get_raster_files(r"D:\CCI_HRLC\Phase1\Processing_and_data\Map_Of_Land_Cover_Agreement_MOLCA\tifs", r"D:\CCI_HRLC\Phase1\Processing_and_data\Map_Of_Land_Cover_Agreement_MOLCA\Siberia_tile_ids.csv")
    #gpkg_path, gpkg_layer = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\validation\siberia_static_area_2019_photointerpreted_UniPV_merged.gpkg", "siberia_static_area_2019_photointerpreted_UniPV_merged"
    #out_dir = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\validation\Siberia"
    #error_matrix_raw(raster_files, gpkg_path, gpkg_layer, ground_truth_col, legend_path, out_dir)
    
    # Amazonia
    #raster_files = get_raster_files(r"D:\CCI_HRLC\Phase1\Processing_and_data\Map_Of_Land_Cover_Agreement_MOLCA\tifs", r"D:\CCI_HRLC\Phase1\Processing_and_data\Map_Of_Land_Cover_Agreement_MOLCA\Amazon_tile_ids.csv")
    #gpkg_path, gpkg_layer = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\validation\amazonia_static_area_2019_photointerpreted_UniTN_merged.gpkg", "amazonia_static_area_2019_photointerpreted_UniTN_merged"
    #out_dir = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\validation\Amazon"
    raster_files = get_raster_files(raster_path, raster_id_records_file_path)
    error_matrix_raw(region_name, raster_files, sample_gpkg_path, sample_gpkg_layer, ground_truth_col, legend_path, out_dir)
    
def error_matrix_ph2_molca(region_name, raster_path, sample_gpkg_path, sample_gpkg_layer, out_dir, legend_path, ground_truth_col = "molca_class"):
    def get_raster_files(fpath):
        return glob.glob(f"{fpath}/MOLCA_*.tif")
    
    # Africa
    #raster_files = get_raster_files(r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCA\Africa_2019\Tiffs")
    #gpkg_path, gpkg_layer = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\validation\africa_static_area_2019_photointerpreted_UniGE_merged.gpkg", "africa_static_area_2019_photointerpreted_UniGE_merged"
    #out_dir = r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCA\Africa_2019\Validation"
    #error_matrix_raw(raster_files, gpkg_path, gpkg_layer, ground_truth_col, legend_path, out_dir)
    
    # Siberia
    #raster_files = get_raster_files(r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCA\Siberia_2019\Tiffs")
    #sample_gpkg_path, sample_gpkg_layer = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\validation\siberia_static_area_2019_photointerpreted_UniPV_merged.gpkg", "siberia_static_area_2019_photointerpreted_UniPV_merged"
    #out_dir = r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCA\Siberia_2019\Validation"
    
    raster_files = get_raster_files(raster_path)
    error_matrix_raw(region_name, raster_files, sample_gpkg_path, sample_gpkg_layer, ground_truth_col, legend_path, out_dir)
    
    
if __name__ == '__main__':
    """Usage:
    python error_matrix.py --region region_name --legend path/to/legend.csv --phase 1 --raster_dir path/to/rasters --raster_id_records_file_path path/to/raster_ids.csv --sample_gpkg_path path/to/samples.gpkg --sample_gpkg_layer layer_name --out path/to/output_dir
    python error_matrix.py --region region_name --legend path/to/legend.csv --phase 2 --raster_dir path/to/rasters --sample_gpkg_path path/to/samples.gpkg --sample_gpkg_layer layer_name --out path/to/output_dir
    """
    parser = argparse.ArgumentParser(description="Evaluate LULC label rasters using the sample points in a GeoJSON/GPKG file.")

    parser.add_argument("--region", type=str, required=True, help="Region name for labeling outputs")
    parser.add_argument("--legend", type=Path, required=True, help="csv file mapping class names → integer codes")
    parser.add_argument("--phase", type=str, required=True, help="The MOLCA phase: '1' or '2'")
    parser.add_argument("--raster_dir", type=Path, required=True, help="Directory containing to-be-evaluated rasters")
    parser.add_argument("--raster_id_records_file_path", type=Path, help="CSV file containing raster IDs (only for phase 1)")
    parser.add_argument("--sample_gpkg_path", type=Path, required=True, help="Path to sample GeoPackage file")
    parser.add_argument("--sample_gpkg_layer", type=str, required=True, help="Name of the sample GeoPackage layer")
    parser.add_argument("--out", type=Path, default=Path("eval_output"), help="Output directory")

    args = parser.parse_args()

    region_name = args.region
    raster_path = args.raster_dir
    sample_gpkg_path, sample_gpkg_layer = args.sample_gpkg_path, args.sample_gpkg_layer
    legend_path = args.legend
    out_dir = args.out
    
    if args.phase == '1':
        if not args.raster_id_records_file_path:
            raise ValueError("raster_id_records_file_path is required for phase 1")
        error_matrix_ph1_molca(region_name, raster_path, args.raster_id_records_file_path, sample_gpkg_path, sample_gpkg_layer, out_dir, legend_path)
    elif args.phase == '2':
        error_matrix_ph2_molca(region_name, raster_path, sample_gpkg_path, sample_gpkg_layer, out_dir, legend_path)
    else:
        raise ValueError("phase must be '1' or '2'")