"""
This script is part of the Phase2/MOLCX validator package.
It is designed to analyze NODATA in the generated maps, especially for MOLCOPA.
"""
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import traceback as stack
import argparse
import numpy as np
import pandas as pd
from rasterio import open as rio_open
from pathlib import Path
from tqdm import tqdm

from config import consts
from utils.file_iter import find_molcopa_files
from utils.timing import only_timing

compute_nodata_mask = lambda data, nodata_value: data == nodata_value
compute_valid_mask = lambda data, nodata_value: data != nodata_value

#--------- single map nodata analysis ---------#
def valid_data_stats(data, nodata_value):
    """
    Calculate the statistics of valid and NODATA pixels in a raster file.
    
    Args:
        data (np.ndarray): The raster data array.
        nodata_value (numeric): The NODATA value.
        
    Returns:
        dict: Statistics including total pixels, NODATA pixels, valid pixels per class, and their ratios.
    """    
    total_pixels = data.size
    nodata_mask = compute_nodata_mask(data, nodata_value)
    nodata_pixels = int(np.sum(nodata_mask))
    valid_pixels = int(total_pixels - nodata_pixels)

    stats = {
        'total_pixels': int(total_pixels),
        'nodata_pixels': nodata_pixels,
        'nodata_ratio': nodata_pixels / total_pixels if total_pixels > 0 else 0.0,
        'valid_pixels': valid_pixels,
        'valid_ratio': valid_pixels / total_pixels if total_pixels > 0 else 0.0,
    }

    # calculate class-wise valid pixel counts and ratios
    valid_data = data[~nodata_mask]
    unique_classes, counts = np.unique(valid_data, return_counts=True)
    for cls, count in zip(unique_classes, counts):
        cls = int(cls)
        cls = consts.MOLCA_Code_Labels.get(cls, cls)  # get class name if available
        stats[f'class_{cls}_count'] = int(count)
        stats[f'class_{cls}_ratio'] = count / valid_pixels if valid_pixels > 0 else 0.0

    return stats

#--------- MAIN: nodata analysis ---------#
def _single_nodata_analysis(raster_path):
    """
    Node data analysis for a single TID.
    """
    
    with rio_open(raster_path) as src:
        data = src.read(1)
        return valid_data_stats(data, src.nodata)

def summarize_nodata_analysis(df):
    """
    Summarize nodata analysis results from multiple TIDs.
    
    """
    # find all class_xx_count columns
    class_count_cols = [c for c in df.columns if c.startswith("class_") and c.endswith("_count")]

    # group by label_pattern and sum the class counts
    summary = df.groupby("label_pattern")[class_count_cols].sum().reset_index()
    summary["valid_pixel_total"] = summary[class_count_cols].sum(axis=1)
    summary['nodata_pixel_total'] = df.groupby("label_pattern")['nodata_pixels'].sum().values

    return summary

# ==============================================================================
# File Handler & Entry Point
# ==============================================================================

#@only_timing
def process_analysis(molcop_source_path, label_file_infos):
    TID = Path(molcop_source_path).name.split('_')[1].split('.')[0]
        
    results = []
    for label_name, label_path in label_file_infos.items():
        result = _single_nodata_analysis(label_path)
        result['label_pattern'] = label_name
        result['tid'] = TID
        #print(result) # DEBUG
        results.append(result)
    return pd.DataFrame(results)
  
# ==============================================================================
# Batch Processing Function
# ==============================================================================
@only_timing
def batch_process_directory(input_dir, output_dir, molcopa_pattern, only_tids,
                            label_file_patterns):
    """
    [Batch function] Processes all matching files in a directory.
    """
    print(f"--- Begin the batch process ---")
    print(f"Input dir: {input_dir}")
    print(f"Output dir: {output_dir}")
    print(f"MOLCOPA pattern: {molcopa_pattern}")

    # Make sure the output dir exists
    os.makedirs(output_dir, exist_ok=True)

    # Find all matched MOLCOPA files
    molcop_files = find_molcopa_files(input_dir, molcopa_pattern)

    if not molcop_files:
        print(f"\nWarning: cannot find matched files in '{input_dir}' with pattern {molcopa_pattern}, please check the input dir and pattern.")
        return

    print(f"\nThere are {len(molcop_files)} files found.")
    success_count = 0
    fail_count = 0

    results = []
    for molcopa_path in tqdm(molcop_files, desc="Processing molcopa file"):
        try:
            #get tid
            tid = Path(molcopa_path).name.split('.')[0].split('_')[-1]
            # 0. Precheck
            if only_tids and tid not in only_tids:
                    print(f"Skip {molcopa_path}")
                    fail_count += 1
                    continue
                
            # 1. find label files
            label_file_infos = {lp: os.path.join(input_dir, f"MOLCOPA_{tid}_label_{lp}.tif")for lp in label_file_patterns}

            # 2. process single file
            df = process_analysis(
                molcop_source_path=molcopa_path,
                label_file_infos=label_file_infos
            )
            if not df.empty:
                results.append(df)
            print(f"  -> Process successfully!")
            success_count += 1

        except Exception as e:
            print(f"  -> !!! Process fail: {os.path.basename(molcopa_path)} !!!")
            print(f"  -> Error information:")
            print(stack.format_exc())
            fail_count += 1
            continue

    # convert results to a single dataframe
    if results:
        final_df = pd.concat(results, axis=0).fillna(0)
        output_csv_path = os.path.join(output_dir, f'nodata_analysis.csv')
        #print(final_df)
        final_df.to_csv(output_csv_path, index=False)
        print(f"\nAll results are saved in {output_csv_path}")
        sum_df = summarize_nodata_analysis(final_df)
        sum_df.to_csv(os.path.join(output_dir, f'nodata_analysis_summary.csv'), index=False)
        print(sum_df)
    else:
        print("\n⚠️ No valid results to save.")

    print("\n--- Batch processing finishes.---")
    print(f"Succeed: {success_count} ")
    print(f"Fail/Skip: {fail_count}")
    
###############################################################################
# CLI
###############################################################################

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate LULC label rasters across thresholds (NODATA)")
    parser.add_argument("--raster_dir", type=Path, required=True, help="Directory containing threshold rasters")
    parser.add_argument("--tids", nargs="*", help="tile id list")
    parser.add_argument("--tid_pattern", default="^MOLCOPA_[a-zA-Z0-9]+\.tif\.tar\.gz$", help='tid pattern to help find tid')
    parser.add_argument("--label_file_pattern", nargs="*", default=["Majority", "N", "N-1"],
                        help="List of thresholds to evaluate")
    parser.add_argument("--out", type=Path, default=Path("eval_output"), help="Output directory")

    args = parser.parse_args()

    batch_process_directory(args.raster_dir, args.out, args.tid_pattern, args.tids, args.label_file_pattern)