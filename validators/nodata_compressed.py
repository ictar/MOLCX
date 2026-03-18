"""
This script is part of the Phase2/MOLCX validator package.
It is designed to analysis NODATA in the generated maps, especially for MOLCOPA.
"""
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import traceback as stack
import tarfile
import tempfile
import argparse, json
import numpy as np
import pandas as pd
import rasterio
from rasterio import open as rio_open
from collections import defaultdict
from pathlib import Path
from tqdm import tqdm
from glob import glob
from deprecated import deprecated 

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

    statics = {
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
        statics[f'class_{cls}_count'] = int(count)
        statics[f'class_{cls}_ratio'] = count / valid_pixels if valid_pixels > 0 else 0.0

    return statics

#--------- multi map nodata comparison analysis ---------#
@deprecated(reason="Useless", version="1.0.0")
def nodata_stats_by_class(reference_data, target_data, nodata_value):
    """
    Calculate NoData statistics for each class in the target_data compared to reference_data.
    
    Parameters:
        reference_data: class reference map (e.g., majority map)
        target_data: class target map (e.g., threshold map)
        nodata_value: value representing NoData in the rasters

    Returns:
        Pandas DataFrame: columns: Class, Total Pixels, NoData Pixels, NoData Ratio
    """
    results = []
    class_labels = sorted(list(np.unique(reference_data)))
    nodata_mask = compute_nodata_mask(target_data, nodata_value)
    
    # target is nodata, reference is class c
    for c in class_labels:
        if c == nodata_value:  # Option: skip nodata
            continue
        mask = reference_data == c
        total = np.sum(mask)
        nodata = np.sum(nodata_mask & mask) # target is nodata & reference is class c
        percent = nodata / total if total > 0 else 0
        results.append({"Class": int(c), "Total Pixels": int(total), 
                        "NoData Pixels": int(nodata), "NoData Ratio": round(percent, 2)})

    return pd.DataFrame(results)

@deprecated(reason="Useless", version="1.0.0")
def spatial_consistency_stats(datas, nodata_value):
    """
    计算空间一致性统计信息。
    """
    nodata_masks = [compute_nodata_mask(data, nodata_value) for data in datas]
    nodata_all = np.logical_and.reduce(nodata_masks) # 哪些像素在多个策略中都为 NoData（共识不确定区）
    nodata_union = np.logical_or.reduce(nodata_masks) # 哪些像素在任意策略中为 NoData（至少一个 NoData 区）

    # 计算 Jaccard Index（空间重叠度）
    jaccard_indices = []
    for i in range(len(nodata_masks)):
        for j in range(i + 1, len(nodata_masks)):
            intersection = np.logical_and(nodata_masks[i], nodata_masks[j])
            union = np.logical_or(nodata_masks[i], nodata_masks[j])
            jaccard_index = np.sum(intersection) / np.sum(union) if np.sum(union) > 0 else 0
            jaccard_indices.append((i, j, jaccard_index))
    return {
        "nodata_all": nodata_all,
        "nodata_union": nodata_union,
        "jaccard_indices": jaccard_indices
    }

@deprecated(reason="Useless", version="1.0.0")
def generate_nodata_mask_stack(raster_paths, output_path):
    """
    生成多个 raster 的 NoData 掩码图，并写入一个多波段 GeoTIFF。

    参数：
        raster_paths (list of str): 输入的栅格路径
        output_path (str): 输出的多波段栅格路径
    """
    nodata_masks = []
    band_names = []
    ref_crs, ref_nodata = None, None

    # 用第一个 raster 作为参考（假设尺寸一致）
    with rasterio.open(raster_paths[0]) as ref:
        profile = ref.profile
        width, height = ref.width, ref.height
        transform = ref.transform
        ref_crs = ref.crs
        dtype = "uint8"
        ref_nodata = ref.nodata

    for idx, path in enumerate(raster_paths):
        with rasterio.open(path) as src:
            if src.width != width or src.height != height:
                raise ValueError(f"Raster size mismatch: {path}")
            if ref_nodata is not None and src.nodata != ref_nodata:
                raise ValueError(f"NODATA value mismatch: {path}")
            if ref_crs is not None and src.crs != ref_crs:
                raise ValueError(f"CRS mismatch: {path}")
            data = src.read(1)
            nodata = src.nodata
            mask = compute_nodata_mask(data, nodata)
            nodata_masks.append(mask.astype(np.uint8))
            band_names.append(Path(path).stem)  # 可根据需要自定义名称

    stacked = np.stack(nodata_masks, axis=0)

    # 写入多波段 GeoTIFF
    profile.update(
        count=len(nodata_masks),
        dtype=dtype,
        nodata=0,
        compress="lzw"
    )

    with rasterio.open(output_path, "w", **profile) as dst:
        for i in range(stacked.shape[0]):
            dst.write(stacked[i], i + 1)
            dst.set_band_description(i + 1, band_names[i])

    print(f"✅ Saved: {output_path}")
    return profile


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

@only_timing
def process_analysis(molcop_source_path, extra_path, label_file_patterns, nodata_value=consts.DEFAULT_TARGET_NO_DATA
                                   ):
    if molcop_source_path.lower().endswith('.tar.gz'):
        print(f"The input file is a compressed file: {molcop_source_path}")
        with tempfile.TemporaryDirectory() as temp_dir:
            with tarfile.open(molcop_source_path, 'r:gz') as tar:
                tar.extractall(path=temp_dir, filter='fully_trusted')
            
            tif_files = glob(os.path.join(temp_dir, 'MOLCOPA_*.tif'), recursive=False)
            if not tif_files:
                raise FileNotFoundError(f"No .tif file in the uncompressed file: {molcop_source_path}")
            TID = Path(molcop_source_path).name.split('_')[1].split('.')[0]

            extracted_molcopa_path = tif_files[0]
            
            # handle extra file
            if extra_path.lower().endswith('.tar.gz'):
                with tarfile.open(extra_path, 'r:gz') as tar:
                    tar.extractall(path=temp_dir, filter='fully_trusted')
               
                # get label file
                label_files = {}
                for label_file_pattern in label_file_patterns:
                    matched_files = glob(os.path.join(temp_dir, label_file_pattern), recursive=False)
                    if not matched_files:
                        raise FileNotFoundError(f"No {label_file_pattern} file in the uncompressed file: {extra_path}")
                    label_files[label_file_pattern] = matched_files[0]
            
            print(f"Find uncompressed molcopa file ({extracted_molcopa_path}) and label files ({label_files})")
                
            results = []
            for label_name, label_path in label_files.items():
                result = _single_nodata_analysis(label_path)
                result['label_pattern'] = label_name
                result['tid'] = TID
                #print(result) # DEBUG
                results.append(result)
            return pd.DataFrame(results)

    else:
        raise ValueError(f"Unsupport file format: {molcop_source_path}. Only .tar.gz file is allowed")

    print(f"Finished! Output file is saved in {output_path}")
  
# ==============================================================================
# Batch Processing Function
# ==============================================================================
def batch_process_directory(input_dir, extra_path, output_dir, molcopa_pattern, only_tids,
                            extra_naming_rule, label_file_patterns, nodata_value=consts.DEFAULT_TARGET_NO_DATA):
    """
    [Batch function] Processes all matching files in a directory.
    """
    print(f"--- Begin the batch process ---")
    print(f"Input dir: {input_dir}")
    print(f"Extra dir: {extra_path}")
    print(f"Output dir: {output_dir}")
    print(f"MOLCOPA pattern: {molcopa_pattern}")

    # Make sure the output dir exists
    os.makedirs(output_dir, exist_ok=True)

    # Find all matched MOLCOPA files
    molcop_files = find_molcopa_files(input_dir, molcopa_pattern)

    if not molcop_files:
        print(f"\nWarning: cannot find matche files in '{input_dir}' with pattern {molcopa_pattern}, please check the input dir and pattern.")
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
            
            # 1. infer name of count file and output file
            base_name = os.path.basename(molcopa_path)
            
            # Find count file
            extra_filename = extra_naming_rule(base_name)
            current_extra_path = os.path.join(extra_path, extra_filename)

            # 2. Check if extra file exists
            if not os.path.exists(current_extra_path):
                print(f"  -> Error: Cannot find corresponding count file: {current_extra_path}. Skip it.")
                fail_count += 1
                continue
            
            print(f"  -> Corresponding extra file: {current_extra_path}")
            print(f"  -> The output file will be saved to {output_dir}")

            # 3. process single file
            df = process_analysis(
                molcop_source_path=molcopa_path,
                extra_path=current_extra_path,
                label_file_patterns=label_file_patterns, nodata_value=nodata_value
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
    parser.add_argument("--label_file_pattern", nargs="*", default=["MOLCOPA_*_label_majority.tif", "MOLCOPA_*_label_threshold_1", "MOLCOPA_*_label_threshold_N-1.tif"],
                        help="List of thresholds to evaluate")
    parser.add_argument("--nodata", type=int, default=255, help="NoData value in rasters")
    parser.add_argument("--out", type=Path, default=Path("eval_output"), help="Output directory")

    args = parser.parse_args()

    def get_extra_filename(molcop_name):
        return molcop_name.replace('.tif.tar.gz', '_extra.tar.gz')

    batch_process_directory(args.raster_dir, args.raster_dir, args.out, args.tid_pattern, args.tids, get_extra_filename, args.label_file_pattern, args.nodata)