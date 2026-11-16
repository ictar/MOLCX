import os,sys
import traceback
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import glob
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio

import argparse

from pathlib import Path
from sklearn.metrics import confusion_matrix, accuracy_score, f1_score, classification_report, ConfusionMatrixDisplay

from tqdm import tqdm
import matplotlib.pyplot as plt

import seaborn as sns

from utils.path import make_sure_dir_exist, search_files_by_pattern
from utils.visualization import plot_classified_map
from utils.raster import align_two_rasters, reclassify_raster_to_temp
from indices import calculate_comprehensive_metrics, OA_PA_UA

###############################################################################
# Utility functions
###############################################################################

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
    

def compare_rasters_directly(raster_files, legend_path:Path, output_dir:Path, output_prefix="comparison"):
    """Directly compare rasters pixel-wise and generate comparison maps and statistics.
    """
    make_sure_dir_exist(output_dir)
    sum_cm = None
    for _, [(raster1_path, raster1_name), (raster2_path, raster2_name)] in enumerate(raster_files):
        raster1_path = Path(raster1_path)
        raster2_path = Path(raster2_path)
        results = calculate_comparison_stats(
            map1_path=raster1_path,
            map1_name=raster1_name,
            map2_path=raster2_path,
            map2_name=raster2_name,
            legend_csv_path=legend_path,
            reference_map_is_map1=True,
            output_dir=output_dir
            )
        output_plot = output_dir / f"{output_prefix}_{raster1_name}_{raster2_name}.png"
        plot_comparison_results(results, output_filename=output_plot)
        
        # sum up all statistics
        # sum confusion matrix
        current_cm = results['confusion_matrix']
        #print("before add, sum_cm:\n", sum_cm,'\ncurrent_cm:\n', current_cm)
        if sum_cm is None:
            sum_cm = pd.DataFrame(current_cm.copy())
        else: sum_cm = sum_cm.add(current_cm, fill_value=0)
        #print("after add, sum_cm:\n", sum_cm)
        
    if len(raster_files) == 1:
        print("Only one pair of raster to be compared, no need to generate the summary!")
        return sum
    
    if sum_cm is not None: sum_cm = sum_cm.fillna(0).astype(int)
    
    # save
    sum_cm_csv_path = output_dir/f"{output_prefix}_sum_confusion_matrix.csv"
    sum_cm.to_csv(sum_cm_csv_path)
    print(f"Summary of Confusion Matrix is saved to {sum_cm_csv_path}")
    sum_oa, sum_pa_ua = OA_PA_UA(sum_cm.astype(float), ds_name="MOLCA")
    sum_oa_csv_path = output_dir/f"{output_prefix}_sum_oa.csv"
    sum_oa.to_csv(sum_oa_csv_path)
    print(f"OA based on Summary of Confusion Matrix is saved to {sum_oa_csv_path}")
    sum_pua_csv_path = output_dir/f"{output_prefix}_sum_pa_ua.csv"
    sum_pa_ua.to_csv(sum_pua_csv_path)
    print(f"OA based on Summary of Confusion Matrix is saved to {sum_pua_csv_path}")
    
    return sum_cm, sum_oa, sum_pa_ua
    
    

def calc_consistency_matrix(raster_files1, raster_files2, labels, nodata=None, normalize=False, reference_is_file1=True):
    """
    Calculates the class consistency matrix (confusion matrix) of the raster classification results corresponding to two thresholds.
    
    Parameters:
      raster_files1 (list of str): raster file paths for the first threshold.
      raster_files2 (list of str): raster file paths for the second threshold.
      labels (list of int): list of class labels.
      nodata (int/float, optional): no data value to be ignored in the rasters.
      normalize (bool): If it is True, returns the normalized probability matrix (row-normalized, sum to 1).
      reference_is_file1 (bool): 
          If True, files in raster_files1 are the geometric reference (files2 are reprojected to match files1).
          If False, files in raster_files2 are the reference.

    Returns:
      numpy.ndarray: class consistency matrix, shape (num_labels, num_labels).
    """

    assert len(raster_files1) == len(raster_files2), f"The number of raster files for the two thresholds must be the same. Got {len(raster_files1)} and {len(raster_files2)}."

    # Initialize total confusion matrix
    # Use float if normalizing later, but int64 is safer for accumulation to prevent overflow
    total_cm = np.zeros((len(labels), len(labels)), dtype=np.int64)

    for i, (file1, file2) in enumerate(zip(raster_files1, raster_files2)):
        try:
            # align the two rasters to the same CRS, resolution and extent
            arr1, arr2, _, meta_nodata = align_two_rasters(file1, file2, reference_is_file1)
            
            ignore_val = nodata if nodata is not None else meta_nodata
            mask = (arr1 != ignore_val) & (arr2 != ignore_val)
            
            valid1 = arr1[mask]
            valid2 = arr2[mask]

            if valid1.size == 0:
                continue
            
            # calculate confusion matrix for this pair of rasters
            cm = confusion_matrix(valid1, valid2, labels=labels)
            total_cm += cm

        except Exception as e:
            print(f"Warning: Failed to process pair {file1} and {file2}: {e}")
            continue

    if normalize:
        total_cm = total_cm.astype(np.float64)
        # normalize the confusion matrix row-wise
        row_sums = total_cm.sum(axis=1, keepdims=True)
        with np.errstate(divide='ignore', invalid='ignore'):
            total_cm = np.divide(total_cm, row_sums, where=row_sums != 0)
        total_cm = np.nan_to_num(total_cm)
        
    return total_cm


def calculate_comparison_stats(map1_path, map1_name, map2_path, map2_name, legend_csv_path, reference_map_is_map1=True, output_dir: Path = None):
    """
    Reads two classified maps, aligns them, and calculates the confusion matrix and statistics for comparison.
    
    Args:
        map1_path (str): Path to the first map file.
        map1_name (str): Name/Label for the first map.
        map2_path (str): Path to the second map file.
        map2_name (str): Name/Label for the second map.
        legend_csv_path (str): Path to the CSV legend file.
        reference_map_is_map1 (bool): 
            If True, Map 1 is the reference (Map 2 is reprojected to match Map 1).
            If False, Map 2 is the reference (Map 1 is reprojected to match Map 2).
    
    Returns:
        dict: a dictionary containing all the necessary data for plotting and analysis
    """
    print(f"--- Starting quantitative analysis: {map1_name} vs {map2_name} ---")
    
    # 0. Load legend
    legend = pd.read_csv(legend_csv_path)
    code2label = dict(zip(legend['Class code'], legend['Label']))
    code2color = dict(zip(legend['Class code'], legend['Color']))

    # 1. Align Rasters and Load Data
    map1_data, map2_data, ref_profile, nodata_val = align_two_rasters(
        map1_path, map2_path, reference_map_is_map1
    )

    # 2. Flatten Data for Statistics
    map1_flat = map1_data.flatten()
    map2_flat = map2_data.flatten()
    print(f"Unique value for {map1_path.name} is {np.unique(map1_flat, equal_nan=False)}")
    print(f"Unique value for {map2_path.name} is {np.unique(map2_flat, equal_nan=False)}")
    
    total_pixels = len(map1_flat)
    
    # handle nodata. Here, valid means both map1 and map2 have valid data
    if nodata_val is not None and not np.isnan(nodata_val):
        mask1_valid = (map1_flat != nodata_val)
        mask2_valid = (map2_flat != nodata_val)
    else:
        # if nodata_val is not defined, we can only rely on NaN to mask invalid data
        mask1_valid = (~np.isnan(map1_flat))
        mask2_valid = (~np.isnan(map2_flat))
       
    valid1_count = np.sum(mask1_valid)
    valid2_count = np.sum(mask2_valid)
    valid_ratio1 = valid1_count / total_pixels
    valid_ratio2 = valid2_count / total_pixels
 
    valid_mask = mask1_valid & mask2_valid
    y_true_valid = map1_flat[valid_mask]
    y_pred_valid = map2_flat[valid_mask]
    
    valid_pixels = len(y_true_valid)
    ignored_pixels = total_pixels - valid_pixels
    print(f"Pixels: Total ({map1_name})={total_pixels}, Valid (Common)={valid_pixels}, Ignored(NoData)={ignored_pixels} ({ignored_pixels/total_pixels:.1%})")

    if valid_pixels == 0:
        print("Error: No valid overlapping pixels found between the two maps.")
        return None
    
    # 3. Determine all unique class codes present in both maps (from VALID pixels only)
    true_unique_codes = np.unique(y_true_valid)
    pred_unique_codes = np.unique(y_pred_valid)
    valid_unique_codes = np.union1d(true_unique_codes, pred_unique_codes).tolist()
    valid_label_names = [code2label.get(c, str(c)) for c in valid_unique_codes]
    print(f"Unique class codes in {map1_name} (valid pixels): {true_unique_codes}")
    print(f"Unique class codes in {map2_name} (valid pixels): {pred_unique_codes}")
    print(f"All unique class codes in both maps (valid pixels): {valid_unique_codes} with labels: {valid_label_names}")
        
    # 4. Calculate Confusion Matrix & Metrics
    print("Calculating confusion matrix...")
    cm = None
    metrics = None
    try:
        # Note: map1 (y_true) vs map2 (y_pred)
        # indices
        cm, metrics = calculate_comprehensive_metrics(
            y_true=y_true_valid, 
            y_pred=y_pred_valid,
            labels=valid_unique_codes,
            label_names=valid_label_names,
            out_dir=output_dir,
            save_prefix=f"{map1_name}_vs_{map2_name}_"
        )
    except Exception as e:
        print(f"Warning: Failed to calculate confusion matrix: {e}")
        import traceback
        traceback.print_exc()
    # -------------- Finish the calculation based on the confusion matrix -------------------
    print("Calculating statistics table...")
    all_codes_raw = np.union1d(np.unique(map1_flat), np.unique(map2_flat)).tolist() # include all codes even those only in nodata areas, to have a complete table. We will handle the labeling of nodata codes in the next step.
    stats_code2label = code2label.copy()
    nodata_label = None
    # Handle NoData label
    if nodata_val is not None:
        # If all_codes_raw has nodata_val, assign it to a label
        if nodata_val in all_codes_raw:
            nodata_label = f"No Data ({nodata_val})"
            stats_code2label[nodata_val] = nodata_label
            
    # Generate labels for stats table
    all_labels_for_stats = [stats_code2label.get(c, f"Unknown {c}") for c in all_codes_raw]
    
    print(f"All class codes for statistics table: {all_codes_raw} and corresponding labels {all_labels_for_stats}")
    
    map1_counts = pd.Series(map1_flat).value_counts().reindex(all_codes_raw, fill_value=0)
    map2_counts = pd.Series(map2_flat).value_counts().reindex(all_codes_raw, fill_value=0)
    
    differences = map1_counts - map2_counts

    diff_pct = np.zeros_like(differences.values, dtype=float)
    np.divide(differences.values * 100, map2_counts.values, out=diff_pct, where=map2_counts.values > 0)
    
    table_data = {
        "Class Code": all_codes_raw,
        "Class Label": all_labels_for_stats,
        f"{map1_name} Count": map1_counts.values,
        f"{map2_name} Count": map2_counts.values,
        "Difference": differences.values,
        f"Diff/{map2_name}_Cnt (%)": diff_pct.round(2)
    }
    df_table = pd.DataFrame(table_data)
    
    # check if sum of differences is zero (should be zero if the two maps have the same total pixel count), if not, print a warning
    if differences.sum() != 0:
        print(f"Warning: The sum of differences between {map1_name} and {map2_name} counts is not zero. This may indicate an issue with the alignment or data loading. Sum of differences: {differences.sum()}")
    
    # 6. Save Results to CSV
    if output_dir:
        # A. save counts and differences
        base_csv = output_dir / f"count_comparison_{map1_name}_vs_{map2_name}.csv"
        df_table.to_csv(base_csv, index=False)
        print(f"Saved counts to: {base_csv.name}")

    # 8. Package Results
    results = {
        "map1_data": map1_data,
        "map2_data": map2_data, 
        "ref_profile": ref_profile,
        "map1_name": map1_name,
        "map2_name": map2_name,
        "map1_valid_count": valid1_count,
        "map2_valid_count": valid2_count,
        "map1_valid_ratio": valid_ratio1,
        "map2_valid_ratio": valid_ratio2,
        "total_pixels": total_pixels,
        "code2label": code2label,
        "code2color": code2color,
        "all_codes": all_codes_raw,
        "labels": all_labels_for_stats,
        "nodata_label": nodata_label,
        "confusion_matrix": cm,
        "cm_codes": valid_unique_codes,
        "cm_labels": valid_label_names,
        "metrics": metrics,
        "df_stats": df_table,
        "map1_counts": map1_counts,
        "map2_counts": map2_counts
    }
    
    print(f"--- Completed quantitative analysis: {map1_name} vs {map2_name} ---")
    return results

###############################################################################
# Plotting
###############################################################################

def plot_consistency_matrix(cm, labels, xlabel, ylabel, title="Class Consistency Matrix", cmap="Blues", out_path=None):
    """
    Plot a heatmap of the class consistency matrix (confusion matrix).
    
    Args:
      cm (numpy.ndarray): confusion matrix, shape (num_labels, num_labels).
      labels (list of str): List of class label names.
      title (str): title of the plot
      cmap (str): Color mapping scheme.
      out_path (str or Path, optional): If provided, save the image to this path, instead of showing.
    """
    plt.figure(figsize=(8, 6))
    sns.heatmap(cm, annot=True, cmap=cmap, xticklabels=labels, yticklabels=labels)
    plt.xlabel(xlabel)
    plt.ylabel(ylabel)
    plt.title(title)
    plt.tight_layout()
    
    if out_path:
        plt.savefig(out_path, dpi=200, bbox_inches='tight')
    else: plt.show()

def plot_comparison_results(results, output_filename=None):
    """
    Use for calculate_comparison_stats, which returns a dict containing all the necessary data for plotting. 
    """
    # get data from results
    map1 = results["map1_data"]
    map2 = results["map2_data"]
    ref_profile = results["ref_profile"]
    map1_name = results["map1_name"]
    map2_name = results["map2_name"]
    map1_valid_ratio = results["map1_valid_ratio"]
    map2_valid_ratio = results["map2_valid_ratio"]
    code2label = results["code2label"]
    code2color = results["code2color"]
    all_codes = results["all_codes"] # including all class codes in map1 or map2
    labels = results["labels"]
    nodata_label = results['nodata_label']
    cm = results["confusion_matrix"] # this cm excludes nodata pixels.
    cm_codes, cm_labels = results["cm_codes"], results["cm_labels"]
    df_table = results["df_stats"]
    map1_counts = results["map1_counts"]
    map2_counts = results["map2_counts"]
    
    # Calculate extent from ref_profile for coordinate plotting consistency
    extent = None
    if ref_profile is not None:
        try:
            bounds = ref_profile.get('bounds')
            if bounds:
                extent = [bounds.left, bounds.right, bounds.bottom, bounds.top]
            else:
                transform = ref_profile.get('transform')
                width = ref_profile.get('width')
                height = ref_profile.get('height')
                if transform and width and height:
                    xs = [transform.c, transform.c + transform.a * width, transform.c + transform.b * height, transform.c + transform.a * width + transform.b * height]
                    ys = [transform.f, transform.f + transform.d * width, transform.f + transform.e * height, transform.f + transform.d * width + transform.e * height]
                    left, right = min(xs), max(xs)
                    bottom, top = min(ys), max(ys)
                    extent = [left, right, bottom, top]
        except Exception as e:
            print(f"Warning: Failed to calculate extent for difference map: {e}")

    print(f"Plotting results for {map1_name} vs {map2_name}...")

    # Create a figure with 2 rows and 3 columns
    fig, axs = plt.subplots(2, 3, figsize=(30, 20))
    
    # 1. Plot Original Maps    
    # Plot Map 1
    plot_classified_map(
        data=map1, 
        src=ref_profile, # 传入之前计算 of profile
        ax=axs[0, 0], 
        title=f"{map1_name} (valid ratio: {map1_valid_ratio*100:.2f}%)", 
        code2label=code2label, code2color=code2color,
        plot_legend=True, 
        legend_kwargs={'loc': 'center left', 'bbox_to_anchor': (1.0, 0.5)}
    )
    
    # Plot Map 2
    plot_classified_map(
        data=map2, 
        src=ref_profile, # 传入之前计算 of profile
        ax=axs[0, 1], 
        title=f"{map2_name} (valid ratio: {map2_valid_ratio*100:.2f}%)", 
        code2label=code2label, 
        code2color=code2color,
        plot_legend=False
    )

    # 2. Difference Map
    diff = (map1 != map2).astype(int)
    im_diff = axs[0, 2].imshow(diff, extent=extent, cmap='coolwarm', interpolation='nearest')
    axs[0, 2].tick_params(axis='y', labelrotation=90)
    axs[0, 2].set_title(f'Difference Map ({map1_name} ≠ {map2_name})')
    fig.colorbar(im_diff, ax=axs[0, 2], orientation='vertical', shrink=0.6)
    
    # 3. Confusion Matrix Plot
    if cm is not None:
        disp = ConfusionMatrixDisplay(confusion_matrix=cm, display_labels=cm_labels)
        disp.plot(include_values=True, cmap='Blues', ax=axs[1,0], xticks_rotation=90)
        axs[1,0].set_xlabel(f"{map2_name}", fontsize=12)
        axs[1,0].set_ylabel(f"{map1_name}", fontsize=12)
        axs[1,0].set_title("Consistency Matrix")
    else:
        axs[1,0].text(0.5, 0.5, "Confusion Matrix Too Large or Failed", ha='center', va='center')
        axs[1,0].axis('off')

    # 4. Histogram Plot
    x = np.arange(len(all_codes))
    bar_width = 0.4
    bars1 = axs[1,1].bar(x - bar_width/2, map1_counts, width=bar_width, label=map1_name, color='skyblue')
    bars2 = axs[1,1].bar(x + bar_width/2, map2_counts, width=bar_width, label=f"{map2_name} (Aligned)", color='salmon')

    axs[1,1].set_xticks(x)
    axs[1,1].set_xticklabels(labels, rotation=90)
    axs[1,1].set_ylabel('Pixel Count')
    axs[1,1].set_title('Pixel Distribution per Class')
    axs[1,1].legend()

    # Add labels on bars
    for bars in [bars1, bars2]:
        for bar in bars:
            height = bar.get_height()
            if height > 0:
                # put all labels on top of each bar
                axs[1,1].annotate(f'{int(height)}',
                            xy=(bar.get_x() + bar.get_width() / 2, height),
                            xytext=(0, 3),
                            textcoords="offset points",
                            ha='center', va='bottom', fontsize=8, rotation=90)

    # 5. Table Plot
    axs[1, 2].axis('off')
    table = axs[1, 2].table(cellText=df_table.values,
                            colLabels=[ele.replace(' ', '\n') for ele in df_table.columns],
                            loc='center',
                            cellLoc='center',
                            colLoc='center')
    table.auto_set_font_size(False)
    table.set_fontsize(10)
    table.scale(1.2, 3) # Adjust scale based on row count

    plt.tight_layout(rect=[0, 0.03, 1, 0.95])
    
    if output_filename:
        # save the figure as svg and 
        plt.savefig(output_filename, dpi=300, bbox_inches='tight')
        # the SVG holds the full maps as vectors: large and slow; COMPARATOR_SAVE_SVG=0 keeps only the PNG
        if os.getenv("COMPARATOR_SAVE_SVG", "1") != "0":
            plt.savefig(output_filename.with_suffix('.svg'), dpi=300, bbox_inches='tight')
            print(f"Plot saved to {output_filename} and {output_filename.with_suffix('.svg')}")
        else:
            print(f"Plot saved to {output_filename} (no SVG: COMPARATOR_SAVE_SVG=0)")
        plt.close(fig)
    else:
        plt.show()
    
###############################################################################
# Usage
###############################################################################

# Exp1: compare MOLCAs
def compare_molca(tids, compare1_dir: Path, compare2_dir: Path, compare1_file_pattern: str, compare2_file_pattern: str, compare1_name: str, compare2_name: str, legend_path: Path, output_dir: Path, gpkg_path=None, gpkg_layer=None, ground_truth_col_name=None):
    """
    Compare MOLCA results in different setting, e.g., phase 1 v.s. phase 2; phase 2 with different inputs
    """
    ignore_tids = []
    for tid in tids:
        raster_files = [compare1_dir / compare1_file_pattern.format(tid=tid), compare2_dir / compare2_file_pattern.format(tid=tid)]
        # check if files exist
        for rf in raster_files:
            if not rf.exists():
                ignore_tids.append(tid)
                print(f"{rf.name} does not exist. SKIP!!!")
                break
        else:
            if gpkg_path and gpkg_layer and ground_truth_col_name:
                # If ground truth is provided, compare rasters with ground truth points and save results to CSV
                output_csv = output_dir / f"{tid}_compare_{compare1_name}_vs_{compare2_name}_results.csv"
                compare_rasters_on_common_points(raster_files, gpkg_path,
                gpkg_layer, ground_truth_col_name, output_csv)
                
            # compare the two rasters directly and save comparison plot
            # Note that the first raster in the list is the reference for alignment, so we put Phase 2 as the first one to see how Phase 1 differs from it.
            compare_rasters_directly([((raster_files[1], f'MOLCA_{tid}_{compare2_name}'), (raster_files[0], f'MOLCA_{tid}_{compare1_name}'))], legend_path, output_dir, output_prefix=f"comparison_{tid}")
            
    print(f"{len(tids)-len(ignore_tids)} tids are compared. {len(ignore_tids)} tids are ignored.")
        

# Exp2: compare MOLCA and EDs
def compare_molca_EDs(tids, ph2_raster_dir: Path, gpkg_path, gpkg_layer, ground_truth_col_name, output_dir: Path):
    for tid in tids:
        raster_files = glob.glob(ph2_raster_dir / f"*{tid}*.tif")
        output_csv = output_dir / f"{tid}_compare_molca_EDs_results.csv"
        compare_rasters_on_common_points(raster_files, gpkg_path,
            gpkg_layer, ground_truth_col_name, output_csv)

# compare MOLCA and ESA CCI LC map, the convention of cci's name is unknown yet, but maybe we can try on the Phase 1
DONE_SUFFIX = ".done"  # <out_dir>/<TID>.done: written last, once every output of the tile is complete


def tile_done_marker(output_dir: Path, tid) -> Path:
    """Marker of a fully compared tile (see compare_molca_esa_cci)."""
    return Path(output_dir) / f"{tid}{DONE_SUFFIX}"


def clear_tile_outputs(output_dir: Path, tid):
    """Removes every output of one tile (all have the TID in their name, incl. the done marker)."""
    for f in Path(output_dir).glob(f"*{tid}*"):
        if f.is_file():
            f.unlink()


class _LinePrefixer:
    """Wraps a text stream and starts every line with a prefix ([TID]), so parallel tiles stay readable in the log."""
    def __init__(self, stream, prefix):
        self.stream, self.prefix, self.at_line_start = stream, prefix, True

    def write(self, s):
        out = []
        for part in s.splitlines(keepends=True):
            if self.at_line_start and not part.startswith(self.prefix):
                out.append(self.prefix)
            out.append(part)
            self.at_line_start = part.endswith("\n")
        self.stream.write("".join(out))
        return len(s)

    def flush(self):
        self.stream.flush()

    def __getattr__(self, name):
        return getattr(self.stream, name)


def compare_one_tile_esa_cci(tid, ph2_raster_dir, esa_cci_raster_dir, cci_nodata, legend_path, reclass_rules, output_dir,
                             gpkg_path=None, gpkg_layer=None, ground_truth_col_name=None, molca_file_pattern="*{tid}*.tif",
                             cci_file_pattern="*{tid}*.tif", molca_name="MOLCA", prefix_output=False):
    """
    Compares one tile (MOLCA vs reclassified ESA CCI HRLC). Independent of the other tiles, so it can run in a worker process.
    Returns (status, tid, reason) with status 'compared', 'ignored' (input missing or ambiguous) or 'failed' (error).
    prefix_output=True starts every printed line with [TID] (used by the parallel run).
    """
    output_dir = Path(output_dir)
    old_out, old_err = sys.stdout, sys.stderr
    if prefix_output:
        sys.stdout, sys.stderr = _LinePrefixer(old_out, f"[{tid}] "), _LinePrefixer(old_err, f"[{tid}] ")
    try:
        # find the rasters
        cci_files = search_files_by_pattern(esa_cci_raster_dir, cci_file_pattern.format(tid=tid), ignore_prefixes=['.','_'])
        molca_files = search_files_by_pattern(ph2_raster_dir, molca_file_pattern.format(tid=tid), ignore_prefixes=['.','_'])
        if len(cci_files) != 1:
            print(f"[{tid}] There should be one and only one cci hrlc file, but we get {len(cci_files)} ({cci_files}).")
            return "ignored", tid, "no CCI raster" if not cci_files else f"{len(cci_files)} CCI rasters"
        cci_file = cci_files[0]
        if len(molca_files) != 1:
            print(f"[{tid}] There should be one and only one molca file, but we get {len(molca_files)} ({molca_files}).")
            return "ignored", tid, f"no {molca_name} raster" if not molca_files else f"{len(molca_files)} {molca_name} rasters"
        molca_file = molca_files[0]

        tmp_reclassed_cci_path = None
        try:
            # start clean: a tile redone after an interruption never mixes old and new files
            clear_tile_outputs(output_dir, tid)
            # since the legend of ESA CCI HRLC is different with MOLCA, we need to reclassified it firstly and then do the comparison based on this reclassified file.
            tmp_reclassed_cci_path = reclassify_raster_to_temp(input_path=cci_file, mapping_dict=reclass_rules, default_nodata=cci_nodata, unmapped_behavior='nodata')
            if gpkg_path and gpkg_layer and ground_truth_col_name:
                # If ground truth is provided, compare rasters with ground truth points and save results to CSV
                output_csv = output_dir / f"{tid}_compare_{molca_name}_esa_cci_results.csv"
                compare_rasters_on_common_points((molca_file, tmp_reclassed_cci_path), gpkg_path,
                gpkg_layer, ground_truth_col_name, output_csv)

            # compare the two rasters directly and save comparison plot
            # IMPORTANT Note that the first raster in the list is the reference for alignment, so we need to decide which one to put first based on whether we want to see how MOLCA differs from ESA CCI or the opposite.
            # By now, we use molca as reference.
            compare_rasters_directly([((molca_file, f'{molca_name}_{tid}_ph2'), (tmp_reclassed_cci_path, f"ESACCI_{tid}"))], legend_path, output_dir, output_prefix=f"comparison_{tid}")
            # every output of the tile is written: mark it as done (last action of the tile)
            tile_done_marker(output_dir, tid).touch()
            return "compared", tid, ""
        except Exception as e:
            print(f"[{tid}] FAILED: {type(e).__name__}: {e}")
            traceback.print_exc()
            return "failed", tid, f"{type(e).__name__}: {e}".replace("\n", " ")
        finally:
            # clear temp files
            if tmp_reclassed_cci_path and os.path.exists(tmp_reclassed_cci_path):
                os.remove(tmp_reclassed_cci_path)
                print(f"Cleaned up temporary file: {tmp_reclassed_cci_path}")
    finally:
        sys.stdout.flush()
        sys.stderr.flush()
        sys.stdout, sys.stderr = old_out, old_err


def _tile_worker(conn, tid, kwargs):
    """Runs in its own process: compares one tile and sends (status, tid, reason) back to the parent."""
    conn.send(compare_one_tile_esa_cci(tid, prefix_output=True, **kwargs))
    conn.close()


def run_tiles_in_processes(tids, n_workers, worker, kwargs):
    """
    Runs worker(conn, tid, kwargs) for every tile, each in a fresh process, at most n_workers at the same time.
    A process that dies without sending a result (e.g. killed when out of memory) makes only its own tile
    'failed'; the other tiles go on. A fresh process per tile also gives all of its memory back when it ends.
    Returns {tid: (status, tid, reason)}.
    """
    import multiprocessing as mp
    from multiprocessing.connection import wait
    os.environ.setdefault("MPLBACKEND", "Agg")  # inherited by the workers: no display needed
    ctx = mp.get_context("spawn")  # fresh interpreters, no fork of a process that holds GDAL / thread state
    pending, running, results = list(tids), {}, {}
    while pending or running:
        while pending and len(running) < n_workers:
            tid = pending.pop(0)
            recv_conn, send_conn = ctx.Pipe(duplex=False)
            proc = ctx.Process(target=worker, args=(send_conn, tid, kwargs), name=f"tile-{tid}")
            proc.start()
            send_conn.close()  # the parent only reads
            running[proc.sentinel] = (tid, proc, recv_conn)
        for sentinel in wait(list(running)):
            tid, proc, recv_conn = running.pop(sentinel)
            proc.join()
            result = None
            try:
                if recv_conn.poll():
                    result = recv_conn.recv()
            except (EOFError, OSError):
                pass
            recv_conn.close()
            if result is None:  # no marker was written: the tile is redone on the next run
                reason = f"worker process died (exit code {proc.exitcode}; negative = killed by signal, e.g. -9 out of memory)"
                print(f"[{tid}] FAILED: {reason}")
                result = ("failed", tid, reason)
            results[tid] = result
            print(f"[{tid}] {result[0]} ({len(results)}/{len(tids)})", flush=True)
    return results


def compare_molca_esa_cci(tids, ph2_raster_dir: Path, esa_cci_raster_dir: Path, cci_nodata:int, legend_path: Path, reclass_rules: dict, output_dir: Path, gpkg_path=None, gpkg_layer=None, ground_truth_col_name=None, molca_file_pattern="*{tid}*.tif", cci_file_pattern="*{tid}*.tif", molca_name="MOLCA", skip_done=False, tile_workers=1):
    """
    Compares MOLCA with ESA CCI HRLC tile by tile (compare_one_tile_esa_cci). Resumable:
      - every tile starts by deleting its old outputs and ends by writing <output_dir>/<TID>.done, so a tile
        killed half-way has no marker and is redone completely on the next run;
      - skip_done=True skips the tiles that already have the marker.
    A tile is 'ignored' when an input is missing or ambiguous (ignored_tids.txt, with the reason) and 'failed'
    when it had both inputs but raised an error (failed_tids.txt, with the error; the other tiles go on).
    tile_workers > 1 compares that many tiles at the same time, each in its own process; the outputs are the
    same as with 1. A worker process that dies (e.g. out of memory) makes only its own tile 'failed'.
    Returns (ignored, failed): lists of (tid, reason), in the order of tids.
    """
    output_dir = Path(output_dir)
    os.makedirs(output_dir, exist_ok=True)
    skipped = [t for t in tids if skip_done and tile_done_marker(output_dir, t).exists()]
    todo = [t for t in tids if t not in set(skipped)]
    kwargs = dict(ph2_raster_dir=ph2_raster_dir, esa_cci_raster_dir=esa_cci_raster_dir, cci_nodata=cci_nodata,
                  legend_path=legend_path, reclass_rules=reclass_rules, output_dir=output_dir, gpkg_path=gpkg_path,
                  gpkg_layer=gpkg_layer, ground_truth_col_name=ground_truth_col_name, molca_file_pattern=molca_file_pattern,
                  cci_file_pattern=cci_file_pattern, molca_name=molca_name)
    tile_workers = max(1, min(int(tile_workers), len(todo) or 1))
    results = {}
    if tile_workers == 1:
        for tid in todo:
            results[tid] = compare_one_tile_esa_cci(tid, **kwargs)
    else:
        print(f"Comparing {len(todo)} tiles with {tile_workers} worker processes")
        results = run_tiles_in_processes(todo, tile_workers, _tile_worker, kwargs)

    compared = [t for t in todo if results[t][0] == "compared"]
    ignored = [(t, results[t][2]) for t in todo if results[t][0] == "ignored"]
    failed = [(t, results[t][2]) for t in todo if results[t][0] == "failed"]

    # tiles of this run that were not compared, kept apart: missing inputs vs errors
    with open(output_dir / "ignored_tids.txt", 'w') as f:
        f.write(f"{len(ignored)} tids are ignored due to missing or multiple input files.\n")
        f.write("Ignored tids:\n")
        for tid, reason in ignored:
            f.write(f"{tid}\t{reason}\n")
    with open(output_dir / "failed_tids.txt", 'w') as f:
        f.write(f"{len(failed)} tids failed with an error (inputs present; see the log for the traceback).\n")
        f.write("Failed tids:\n")
        for tid, reason in failed:
            f.write(f"{tid}\t{reason}\n")
    print(f"{len(compared)} tids are compared, {len(skipped)} skipped (already done), "
          f"{len(ignored)} ignored (missing inputs: {[t for t, _ in ignored]}), "
          f"{len(failed)} failed (errors: {[t for t, _ in failed]}).")
    return ignored, failed

if __name__ == '__main__':
    #gpkg_path = r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\Validation\africa_static_area_2019_photointerpreted_UniGE_with_molca_ph1.gpkg"
    #gpkg_layer = 'africa_static_area_2019_photointerpreted_UniGE_with_molca'
    #ground_truth_col_name = "molca_code"

    #tids = ['36PTQ', '36NYP', '36NXP', '35PRS', '37PES', '37PHL', '37PGN', '36PVB', '36NZL']
    #ph1_raster_dir = r"D:\CCI_HRLC\Phase1\Processing_and_data\Map_Of_Land_Cover_Agreement_MOLCA\tifs"
    #ph2_raster_dir = r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Cycle1_processing\MOLCA_Africa_2019\Results\Stats.paral.pro.all"
    
    """Usage:
    1. To compare Phase 1 and Phase 2 MOLCA results:
       python comparator.py --compare_ph1_ph2 --tids 36NYP 36NXP 35PRS --compared_raster_dir /path/to/ph1/rasters --molca_ph2_raster_dir /path/to/ph2/rasters --legend /path/to/legend.csv --sample_gpkg_path /path/to/sample.gpkg --sample_gpkg_layer sample_layer_name --ground_truth_col molca_code --out /path/to/output_dir
    2. To compare MOLCA results with Existing Datasets:
       python comparator.py --compare_molca_EDs --tids 36NYP 36NXP 35PRS --molca_ph2_raster_dir /path/to/ph2/rasters --sample_gpkg_path /path/to/sample.gpkg --sample_gpkg_layer sample_layer_name --ground_truth_col molca_code --out /path/to/output_dir
    3. To compare MOLCA results with ESA CCI HRLC:
       python comparator.py --compare_molca_esa_cci --tids 36NYP 36NXP 35PRS --compared_raster_dir /path/to/cci_hrlc/rasters  --molca_ph2_raster_dir /path/to/ph2/rasters --sample_gpkg_path /path/to/sample.gpkg --sample_gpkg_layer sample_layer_name --ground_truth_col molca_code --out /path/to/output_dir
    """
    
    parser = argparse.ArgumentParser(description="Compare raster classification results.")
    parser.add_argument("--compare_molca", action="store_true", help="Compare different MOLCA results.")
    parser.add_argument("--compare_molca_EDs", action="store_true", help="Compare MOLCA results with Existing Datasets.")
    parser.add_argument("--compare_molca_esa_cci", action="store_true", help="Compare MOLCA results with ESA CCI HRLC.")
    
    parser.add_argument("--sample_gpkg_path", type=Path, required=False, help="Path to sample GeoPackage file")
    parser.add_argument("--sample_gpkg_layer", type=str, required=False, help="Name of the sample GeoPackage layer")
    parser.add_argument("--ground_truth_col", type=str, default="molca_code", help="Column name in the sample GeoPackage that contains ground truth labels")
    
    parser.add_argument("--tids", nargs="+", help="List of tile IDs to compare. `tids` or `tid_file` must be provided.")
    parser.add_argument("--tid_file", type=Path, help="File path, which contains a list of tile IDs to compare (one tid one line). `tids` or `tid_file` must be provided.")
    
    parser.add_argument("--compared_raster_dir", type=Path, help="Directory containing raster files to be compared")
    parser.add_argument("--compared_raster_nodata", type=int, help="Nodata of the compared rasters")
    parser.add_argument("--compared_raster_recrule", type=Path, help="Path of the reclassification rule which is used to reclassify the compared raster to molca")
    parser.add_argument("--compared_raster_file_pattern", type=str, default="*{tid}*.tif", help="File pattern for the compared raster files, which should contain `{tid}` as a placeholder for tile id. Default is `*{tid}*.tif`.")
    parser.add_argument("--compared_name", type=str, help="Name of the compared raster")
    
    parser.add_argument("--molca_ph2_raster_dir", type=Path, help="Directory containing Phase 2 MOLCA raster files (named like MOLCA_{tid}_F.tif)")
    parser.add_argument("--molca_ph2_raster_file_pattern", type=str, default="MOLCA_{tid}_F.tif", help="File pattern for the molca ph2 raster files, which should contain `{tid}` as a placeholder for tile id. Default is `MOLCA_{tid}_F.tif`.")
    parser.add_argument("--molca_name", type=str, help="Name of the molca raster")
    parser.add_argument("--skip_done", action="store_true",
                        help="--compare_molca_esa_cci: skip the tiles that already have <out>/<TID>.done (resume after an interruption).")
    parser.add_argument("--tile_workers", type=int, default=int(os.getenv("COMPARATOR_TILE_WORKERS", "1")),
                        help="--compare_molca_esa_cci: number of tiles compared at the same time, one process each "
                             "(default: $COMPARATOR_TILE_WORKERS or 1). Memory use grows with it.")

    parser.add_argument("--out", type=Path, default=Path("eval_output"), help="Output directory")
    
    parser.add_argument("--legend", type=Path, required=True, help="csv file mapping class names → integer codes")
    
    args = parser.parse_args()
    
    compared_raster_nodata = args.compared_raster_nodata
    compared_raster_reclass_rule_path = args.compared_raster_recrule
    compared_raster_reclass_rules = None
    if compared_raster_reclass_rule_path:
        compared_raster_reclass_rule_path = Path(compared_raster_reclass_rule_path)
        if not compared_raster_reclass_rule_path.exists():
            print(f"{compared_raster_reclass_rule_path} is not exist!!")
            exit(-1)
        # load the rule to dict
        tmp_df = pd.read_csv(compared_raster_reclass_rule_path)
        compared_raster_reclass_rules = dict(zip(tmp_df['origin'], tmp_df['target']))
    
    # handle tid_file and tids
    tids = []
    if not args.tids and not args.tid_file:
        print("`tids` or `tid_file` must be provided.")
        exit(-1)
    if args.tids:
        tids.extend(args.tids)
    if args.tid_file:
        with open(args.tid_file) as f:
            tids.extend([ele.strip() for ele in f.readlines()])
    
    print(f"We have {len(tids)} TIDS to compare")
    if args.compare_molca:
        compare_molca(
            tids=tids, 
            compare1_dir=args.compared_raster_dir, 
            compare2_dir=args.molca_ph2_raster_dir,
            compare1_file_pattern=args.compared_raster_file_pattern,compare2_file_pattern=args.molca_ph2_raster_file_pattern,
            compare1_name=args.compared_name, compare2_name=args.molca_name, 
            legend_path=args.legend,
            output_dir=args.out,
            gpkg_path=args.sample_gpkg_path,
            gpkg_layer=args.sample_gpkg_layer,
            ground_truth_col_name=args.ground_truth_col
        )

    elif args.compare_molca_EDs:
        compare_molca_EDs(
            tids=tids, 
            ph2_raster_dir=args.molca_ph2_raster_dir, 
            gpkg_path=args.sample_gpkg_path,
            gpkg_layer=args.sample_gpkg_layer,
            ground_truth_col_name=args.ground_truth_col,
            output_dir=args.out
        )
    elif args.compare_molca_esa_cci:
        if len(compared_raster_reclass_rules) == 0:
            print(f"Valid `compared_raster_recrule` value should be passed if you want to compare ESA CCI HRLC with MOLCA.")
            exit(-1)
        else:
            print("The reclassified rules are ", compared_raster_reclass_rules)
            
        _, failed_tiles = compare_molca_esa_cci(
            tids=tids, 
            ph2_raster_dir=args.molca_ph2_raster_dir, 
            esa_cci_raster_dir=args.compared_raster_dir,
            cci_nodata=compared_raster_nodata,
            reclass_rules=compared_raster_reclass_rules,
            legend_path=args.legend,
            gpkg_path=args.sample_gpkg_path,
            gpkg_layer=args.sample_gpkg_layer,
            ground_truth_col_name=args.ground_truth_col,
            output_dir=args.out,
            cci_file_pattern=args.compared_raster_file_pattern,
            molca_file_pattern=args.molca_ph2_raster_file_pattern,
            molca_name=args.molca_name or "MOLCA",
            skip_done=args.skip_done,
            tile_workers=args.tile_workers,
        )
        if failed_tiles:  # errors, not missing inputs: report them to the caller
            sys.exit(1)