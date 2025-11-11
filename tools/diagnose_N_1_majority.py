"""
Module for transforming existing MOLCOPA to land cover maps.
"""
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import tarfile
import tempfile
import glob
import rasterio
import numpy as np
import numpy.ma as ma
import pandas as pd

from pathlib import Path
from tqdm import tqdm
from colorama import Fore, Style

from config import consts
from utils.file_iter import find_molcopa_files
from utils.timing import only_timing

# ==============================================================================
# DEFINE DIAGNOSE FUNCTIONS
# ==============================================================================
def valid_n_1_nodata_majority(molcopa_path, count_path, majority_path, n_1_path):
    """
    return statistics when N-1 data is valid and majority data equals to nodata, together with count data
    """
    # read rasters
    with rasterio.open(count_path) as count_src, \
         rasterio.open(majority_path) as majority_src, \
         rasterio.open(n_1_path) as n_1_src:
        
        count_data = count_src.read(1)
        majority_data = majority_src.read(1)
        n_1_data = n_1_src.read(1)

        # valid N-1 and majority is nodata
        nodata_value = majority_src.nodata
        if nodata_value is None:
            nodata_mask = np.isnan(majority_data)
        else:
            nodata_mask = (majority_data == nodata_value)
        target_mask = (n_1_data != nodata_value) & nodata_mask
        target_n_1_values = n_1_data[target_mask]
        # get count values
        target_count_values = count_data[target_mask]
        # calculate (n_1 value, count value) statistics
        stats = {}
        unique_n_1_values, n_1_counts = np.unique(target_n_1_values, return_counts=True)
        for n_1_value, _ in zip(unique_n_1_values, n_1_counts):
            # for each n_1 value, get corresponding count values and their statistics
            corresponding_count_values = target_count_values[target_n_1_values == n_1_value]
            unique_count_values, count_counts = np.unique(corresponding_count_values, return_counts=True)
            stats[n_1_value] = dict(zip(unique_count_values.tolist(), count_counts.tolist()))
        print(f"  -> Statistics of valid N-1 and majority is nodata:")
        # return pandas dataframe
        stats_df = pd.DataFrame.from_dict(stats, orient='index')
        if not stats_df.empty:
            stats_df['molcopa_path'] = os.path.basename(molcopa_path)
        print(stats_df)
        return stats_df

def valid_n_1_different_majority(molcopa_path, count_path, majority_path, n_1_path):
    """
    Return DataFrame of pixels where N-1 data is valid and different from majority data,
    including their MOLCOPA multi-band values and count values.  
    """
    # read rasters
    with rasterio.open(molcopa_path) as molcopa_src, \
        rasterio.open(count_path) as count_src, \
         rasterio.open(majority_path) as majority_src, \
         rasterio.open(n_1_path) as n_1_src:
        
        molcopa_data = molcopa_src.read()  # shape: (bands, H, W)
        count_data = count_src.read(1)
        majority_data = majority_src.read(1)
        n_1_data = n_1_src.read(1)

        nodata_n1 = n_1_src.nodata
        nodata_majority = majority_src.nodata

        # mask: both valid but different
        valid_n_1 = (n_1_data != nodata_n1)
        valid_majority = (majority_data != nodata_majority)
        target_mask = valid_n_1 & valid_majority & (n_1_data != majority_data)
        if np.sum(target_mask) == 0:
            print("⚠️ No pixels found where N-1 and Majority differ.")
            return pd.DataFrame()
        
        # extract values
        target_n_1_values = n_1_data[target_mask]
        target_majority_values = majority_data[target_mask]
        target_count_values = count_data[target_mask]
        # extract MOLCOPA values for each band
        molcopa_values = [band[target_mask] for band in molcopa_data]

        # build dataframe
        data = {
            "n_1_value": target_n_1_values,
            "majority_value": target_majority_values,
            "count_value": target_count_values
        }
        band_names = molcopa_src.descriptions
        for i, band_values in enumerate(molcopa_values, start=1):
            # Use band name if available, else use generic name
            if band_names and band_names[i-1]:
                band_key = " ".join(band_names[i-1].split('_')[2:]) if '_' in band_names[i-1] else band_names[i-1]
            else:
                band_key = f"band_{i}"
            data[band_key] = band_values
        
        df = pd.DataFrame(data)

        return df

# ==============================================================================
# File Handler & Entry Point
# ==============================================================================
@only_timing
def process_analysis(molcop_source_path, extra_path, diagnose_func, nodata_value=consts.DEFAULT_TARGET_NO_DATA
                                   ):
    if molcop_source_path.lower().endswith('.tar.gz'):
        print(f"The input file is a compressed file: {molcop_source_path}")
        with tempfile.TemporaryDirectory() as temp_dir:
            with tarfile.open(molcop_source_path, 'r:gz') as tar:
                tar.extractall(path=temp_dir, filter='fully_trusted')
            
            tif_files = glob.glob(os.path.join(temp_dir, 'MOLCOPA_*.tif'), recursive=False)
            if not tif_files:
                raise FileNotFoundError(f"No .tif file in the uncompressed file: {molcop_source_path}")
            
            extracted_molcopa_path = tif_files[0]
            
            # handle extra file
            if extra_path.lower().endswith('.tar.gz'):
                with tarfile.open(extra_path, 'r:gz') as tar:
                    tar.extractall(path=temp_dir, filter='fully_trusted')
                # get count file
                count_tif_files = glob.glob(os.path.join(temp_dir, 'MOLCOPA_*_mcm_count.tif'), recursive=False)
                if not count_tif_files:
                    raise FileNotFoundError(f"No count.tif file in the uncompressed file: {count_path}")
                count_path = count_tif_files[0]
                # get majority file
                majority_tif_files = glob.glob(os.path.join(temp_dir, 'MOLCOPA_*_label_majority.tif'), recursive=False)
                if not majority_tif_files:
                    raise FileNotFoundError(f"No majority.tif file in the uncompressed file: {count_path}")
                majority_path = majority_tif_files[0]
                # get N-1 file
                n_1_tif_files = glob.glob(os.path.join(temp_dir, 'MOLCOPA_*_label_threshold_N-1.tif'), recursive=False)
                if not n_1_tif_files:
                    raise FileNotFoundError(f"No N-1.tif file in the uncompressed file: {count_path}")
                n_1_path = n_1_tif_files[0]

            
            print(f"Find uncompressed molcopa file ({extracted_molcopa_path}) and used files ({count_path}, {majority_path}, {n_1_path})")
                
            return diagnose_func(
                molcopa_path=extracted_molcopa_path,
                count_path=count_path,
                majority_path=majority_path,
                n_1_path=n_1_path
            )

    elif molcop_source_path.lower().endswith(('.tif', '.tiff')):
        print(f"The input file is a TIFF file: {molcop_source_path}")
        return diagnose_func(
                molcopa_path=extracted_molcopa_path,
                count_path=count_path,
                majority_path=majority_path,
                n_1_path=n_1_path
            )
    else:
        raise ValueError(f"Unsupport file format: {molcop_source_path}. Only .tif or .tar.gz file is allowed")

    print(f"Finished! Output file is saved in {output_path}")
  
# ==============================================================================
# Batch Processing Function
# ==============================================================================
def batch_process_directory(input_dir, count_dir, output_dir, molcopa_pattern, 
                            extra_naming_rule, only_tids, diagnose_func):
    """
    [Batch function] Processes all matching files in a directory.

    Parameters:
    - input_dir (str): Directory containing MOLCOPA source files (.tif or .tar.gz).
    - count_dir (str): Directory containing corresponding count raster files.
    - output_dir (str): Directory to save the results.
    - molcopa_pattern (str): Glob pattern used to search for MOLCOPA files in input_dir (e.g., '*_molcop.tif').
    - extra_naming_rule (function): A function that takes a MOLCOPA file name as input and returns the corresponding extra file name.
    - only_tids (list): If it is not empty, we will handle files whose tid within this parameter. Otherwise, all file are handeld
    - **kwargs: Additional arguments passed to the processing function (min_datasets, strategy_name, etc.).
    """
    print(f"--- Begin the batch process ---")
    print(f"Input dir: {input_dir}")
    print(f"Count dir: {count_dir}")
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
            extra_path = os.path.join(count_dir, extra_filename)

            # 2. Check if extra file exists
            if not os.path.exists(extra_path):
                print(f"  -> Error: Cannot find corresponding count file: {extra_path}. Skip it.")
                fail_count += 1
                continue
            
            print(f"  -> Corresponding extra file: {extra_path}")
            print(f"  -> The output file will be saved to {extra_path}")

            # 3. process single file
            df = process_analysis(
                molcop_source_path=molcopa_path,
                extra_path=extra_path,
                diagnose_func=diagnose_func
            )
            if not df.empty:
                results.append(df)
            print(f"  -> Process successfully!")
            success_count += 1

        except Exception as e:
            print(f"  -> !!! Process fail: {os.path.basename(molcopa_path)} !!!")
            print(f"  -> Error information: {e}")
            fail_count += 1
            continue

    # convert results to a single dataframe
    if results:
        final_df = pd.concat(results, axis=0)
        diagnose_func_name = diagnose_func.__name__
        output_csv_path = os.path.join(output_dir, f'{diagnose_func_name}.csv')
        print(final_df)
        final_df.to_csv(output_csv_path)
        print(f"\nAll results are saved in {output_csv_path}")
    else:
        print("\n⚠️ No valid results to save.")

    print("\n--- Batch processing finishes.---")
    print(f"Succeed: {success_count} ")
    print(f"Fail/Skip: {fail_count}")

# --- Usage Example ---
if __name__ == '__main__':
    
    # --- 1. Configuration ---
    #INPUT_DIRECTORY = r'D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCOPA\Africa_2019\Tiffs'
    #COUNT_DIRECTORY = r'D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCOPA\Africa_2019\Tiffs'
    #OUTPUT_DIRECTORY = r'D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCOPA\Africa_2019\LandCover'
    INPUT_DIRECTORY = r"/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Static_products_processing/MOLCOPA/Africa_2019/Tiffs"
    EXTRA_DIRECTORY = r"/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Static_products_processing/MOLCOPA/Africa_2019/Tiffs"
    OUTPUT_DIRECTORY = r"/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Static_products_processing/MOLCOPA/Africa_2019/Stats"

    # Define the pattern of MOLCOPA file name
    MOLCOP_FILE_PATTERN = r"^MOLCOPA_[a-zA-Z0-9]+\.tif\.tar\.gz$"
    
    # Define TIDs
    ONLY_TIDS = []#'33NWH', '33NWJ', '34NBN', '34NBP', '34NCN', '34NDL', '34NDM', '34NEN', '34NFN', '34PDQ', '34PFS', '34PGS', '35NQA', '35NQB', '35NRA', '35NRB', '37NGC', '37NGD', '37NHD', '38NKJ']

    # Define how to infer the name of count file based on the name of MOLCOPA
    def get_extra_filename(molcop_name):
        return molcop_name.replace('.tif.tar.gz', '_extra.tar.gz')

    #batch_process_directory(INPUT_DIRECTORY, EXTRA_DIRECTORY, OUTPUT_DIRECTORY, MOLCOP_FILE_PATTERN, 
    #                        get_extra_filename, ONLY_TIDS, diagnose_func=valid_n_1_nodata_majority)
    batch_process_directory(INPUT_DIRECTORY, EXTRA_DIRECTORY, OUTPUT_DIRECTORY, MOLCOP_FILE_PATTERN, 
                            get_extra_filename, ONLY_TIDS, diagnose_func=valid_n_1_different_majority)