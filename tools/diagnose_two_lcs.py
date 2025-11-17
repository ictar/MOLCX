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
def valid_lc1_nodata_lc2(molcopa_path, count_path, lc1_path, lc2_path):
    """
    return statistics when lc1 data is valid and lc2 data equals to nodata, together with count data
    """
    # read rasters
    with rasterio.open(count_path) as count_src, \
         rasterio.open(lc1_path) as lc1_src, \
         rasterio.open(lc2_path) as lc2_src:
        
        count_data = count_src.read(1)
        lc1_data = lc1_src.read(1)
        lc2_data = lc2_src.read(1)

        # valid lc1 and lc2 is nodata
        nodata_value = lc2_data.nodata
        if nodata_value is None:
            nodata_mask = np.isnan(lc2_data)
        else:
            nodata_mask = (lc2_data == nodata_value)
        target_mask = (lc1_data != nodata_value) & nodata_mask
        target_lc1_values = lc1_data[target_mask]
        # get count values
        target_count_values = count_data[target_mask]
        # calculate (n_1 value, count value) statistics
        stats = {}
        unique_lc1_values, lc1_counts = np.unique(target_lc1_values, return_counts=True)
        for lc1_value, _ in zip(unique_lc1_values, lc1_counts):
            # for each n_1 value, get corresponding count values and their statistics
            corresponding_count_values = target_count_values[target_lc1_values == lc1_value]
            unique_count_values, count_counts = np.unique(corresponding_count_values, return_counts=True)
            stats[lc1_value] = dict(zip(unique_count_values.tolist(), count_counts.tolist()))
        print(f"  -> Statistics of valid landcover map1 and landcover map2 is nodata:")
        # return pandas dataframe
        stats_df = pd.DataFrame.from_dict(stats, orient='index')
        if not stats_df.empty:
            stats_df['molcopa_path'] = os.path.basename(molcopa_path)
        print(stats_df)
        return stats_df

def valid_lc1_different_lc2(molcopa_path, count_path, lc1_path, lc2_path):
    """
    Return DataFrame of pixels where lc1 data is valid and different from lc2 data,
    including their MOLCOPA multi-band values and count values.  
    """
    # read rasters
    with rasterio.open(molcopa_path) as molcopa_src, \
        rasterio.open(count_path) as count_src, \
         rasterio.open(lc1_path) as lc1_src, \
         rasterio.open(lc2_path) as lc2_src:
        
        molcopa_data = molcopa_src.read()  # shape: (bands, H, W)
        count_data = count_src.read(1)
        lc1_data = lc1_src.read(1)
        lc2_data = lc2_src.read(1)

        nodata_lc1 = lc1_data.nodata
        nodata_lc2 = lc2_data.nodata

        # mask: both valid but different
        valid_lc1 = (lc1_data != nodata_lc1)
        valid_lc2 = (nodata_lc2 != nodata_lc2)
        target_mask = valid_lc1 & valid_lc2 & (lc1_data != nodata_lc2)
        if np.sum(target_mask) == 0:
            print("⚠️ No pixels found where landcover map1 and landcover map2 differ.")
            return pd.DataFrame()
        
        # extract values
        target_lc1_values = lc1_data[target_mask]
        target_lc2_values = lc2_data[target_mask]
        target_count_values = count_data[target_mask]
        # extract MOLCOPA values for each band
        molcopa_values = [band[target_mask] for band in molcopa_data]

        # build dataframe
        data = {
            "lc1_value": target_lc1_values,
            "lc2_value": target_lc2_values,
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
def process_analysis(molcop_source_path, extra_path, diagnose_func, lc1_file_pattern, lc2_file_pattern, nodata_value=consts.DEFAULT_TARGET_NO_DATA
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
                # get landcover map1 file
                lc1_tif_files = glob.glob(os.path.join(temp_dir, lc1_file_pattern), recursive=False)
                if not lc1_tif_files:
                    raise FileNotFoundError(f"No landcover map1 tif file in the uncompressed file: {count_path}")
                lc1_path = lc1_tif_files[0]
                # get landcover map2 file
                lc2_tif_files = glob.glob(os.path.join(temp_dir, lc2_file_pattern), recursive=False)
                if not lc2_tif_files:
                    raise FileNotFoundError(f"No landcover map2 tif file in the uncompressed file: {count_path}")
                lc2_path = lc2_tif_files[0]

            
            print(f"Find uncompressed molcopa file ({extracted_molcopa_path}) and used files ({count_path}, {lc1_path}, {lc2_path})")
                
            return diagnose_func(
                molcopa_path=extracted_molcopa_path,
                count_path=count_path,
                lc1_path=lc1_path,
                lc2_path=lc2_path
            )

    elif molcop_source_path.lower().endswith(('.tif', '.tiff')):
        print(f"The input file is a TIFF file: {molcop_source_path}")
        return diagnose_func(
                molcopa_path=extracted_molcopa_path,
                count_path=count_path,
                lc1_path=lc1_path,
                lc2_path=lc2_path
            )
    else:
        raise ValueError(f"Unsupport file format: {molcop_source_path}. Only .tif or .tar.gz file is allowed")

    print(f"Finished! Output file is saved in {output_path}")
  
# ==============================================================================
# Batch Processing Function
# ==============================================================================
def batch_process_directory(input_dir, extra_dir, output_dir, molcopa_pattern, 
                            extra_naming_rule, only_tids, diagnose_func, lc1_file_pattern, lc2_file_pattern):
    """
    [Batch function] Processes all matching files in a directory.

    Parameters:
    - input_dir (str): Directory containing MOLCOPA source files (.tif or .tar.gz).
    - extra_dir (str): Directory containing corresponding extra raster files.
    - output_dir (str): Directory to save the results.
    - molcopa_pattern (str): Glob pattern used to search for MOLCOPA files in input_dir (e.g., '*_molcop.tif').
    - extra_naming_rule (function): A function that takes a MOLCOPA file name as input and returns the corresponding extra file name.
    - only_tids (list): If it is not empty, we will handle files whose tid within this parameter. Otherwise, all file are handeld
    - **kwargs: Additional arguments passed to the processing function (min_datasets, strategy_name, etc.).
    """
    print(f"--- Begin the batch process ---")
    print(f"Input dir: {input_dir}")
    print(f"Extra dir: {extra_dir}")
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
            
            # 1. infer name of extra file and output file
            base_name = os.path.basename(molcopa_path)
            
            # Find extra file
            extra_filename = extra_naming_rule(base_name)
            extra_path = os.path.join(extra_dir, extra_filename)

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
                diagnose_func=diagnose_func,
                lc1_file_pattern=lc1_file_pattern, lc2_file_pattern=lc2_file_pattern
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
    ## DIRECTORY FOR TESTING ON Windows
    INPUT_DIRECTORY = r'D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCOPA\Africa_2019\Tiffs'
    EXTRA_DIRECTORY = r'D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCOPA\Africa_2019\LandCover'
    OUTPUT_DIRECTORY = r'D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCOPA\Africa_2019\Stats'
    ## DIRECTORY FOR TESTING ON MAC
    #INPUT_DIRECTORY = r"/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Static_products_processing/MOLCOPA/Africa_2019/Tiffs"
    #EXTRA_DIRECTORY = r"/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Static_products_processing/MOLCOPA/Africa_2019/Tiffs"
    #OUTPUT_DIRECTORY = r"/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Static_products_processing/MOLCOPA/Africa_2019/Stats"

    # Define the pattern of MOLCOPA file name
    MOLCOP_FILE_PATTERN = r"^MOLCOPA_[a-zA-Z0-9]+\.tif\.tar\.gz$"
    LC1_FILE_PATTERN = r'MOLCOPA_*_label_maximum_3_0.6.tif'
    LC2_FILE_PATTERN = r'MOLCOPA_*_label_maximum_3_0.67.tif'
    
    # Define TIDs
    ONLY_TIDS = ['33NWH', '33NWJ', '34NBN', '34NBP', '34NCN', '34NDL', '34NDM', '34NEN', '34NFN', '34PDQ', '34PFS', '34PGS', '35NQA', '35NQB', '35NRA', '35NRB', '37NGC', '37NGD', '37NHD', '38NKJ']

    # Define how to infer the name of count file based on the name of MOLCOPA
    def get_extra_filename(molcop_name):
        return molcop_name.replace('.tif.tar.gz', '_extra.tar.gz')

    #batch_process_directory(INPUT_DIRECTORY, EXTRA_DIRECTORY, OUTPUT_DIRECTORY, MOLCOP_FILE_PATTERN, 
    #                        get_extra_filename, ONLY_TIDS, diagnose_func=valid_lc1_nodata_lc2)
    batch_process_directory(INPUT_DIRECTORY, EXTRA_DIRECTORY, OUTPUT_DIRECTORY, MOLCOP_FILE_PATTERN, 
                            get_extra_filename, ONLY_TIDS, diagnose_func=valid_lc1_different_lc2, lc1_file_pattern=LC1_FILE_PATTERN, lc2_file_pattern=LC2_FILE_PATTERN)