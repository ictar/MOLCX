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

from pathlib import Path
from tqdm import tqdm
from colorama import Fore, Style

from config import consts
from utils.file_iter import find_molcopa_files
from utils.timing import only_timing

# ==============================================================================
# DEFINE UTILITY FUNCTIONS
# ==============================================================================

def _build_code_map_from_metadata(band_descriptions, label_code_map):
    """
    Get index to code array from band descriptions and land-code mapping
    """
    print("  -> Building band index to class code map...")
    index_to_code_list = []
    
    if not band_descriptions:
        raise ValueError("Raster has no band descriptions (band names) to parse.")

    print(f"[DEBUG] band descriptions is {band_descriptions}")
    
    for i, band_name in enumerate(band_descriptions):
        # Pase format: MOLCOPA_{tid}_{land cover class label}
        parts = band_name.split('_')
        
        if len(parts) < 3 or parts[0] != 'MOLCOPA':
            raise ValueError(f"Band name '{band_name}' at index {i} (Band {i+1}) "
                             f"does not match expected format 'MOLCOPA_{{tid}}_{{label}}'.")
        
        label = '_'.join(parts[2:])
        
        if label not in label_code_map:
            raise ValueError(f"Label '{label}' (from band '{band_name}') "
                             f"not found in consts.MOLCA_Label_Codes.")
        
        code = label_code_map[label]
        index_to_code_list.append(code)
    
    print(f"  -> Map built: {list(zip(range(len(index_to_code_list)), index_to_code_list))}")
    return np.array(index_to_code_list, dtype=np.uint8)

# ==============================================================================
# STRATEGY IMPLEMENTATIONS
# ==============================================================================
def strategy_maximum_probability(molcopa_data: ma.MaskedArray, 
                                 count_data: ma.MaskedArray, 
                                 **kwargs):
    """
    Strategy: Maximum probability
    Return:
    - land_cover_class (np.ndarray): land cover class with maximum probability (1-based).
    - confidence_metric (np.ma.MaskedArray): maximum probability of each pixel
    """
    print("  -> Executing 'maximum' strategy.")
    code_map = kwargs.get('code_map')
    if code_map is None:
        raise ValueError("Internal error: 'code_map' was not provided to strategy.")
    # maximum probaility is the confidence metric
    confidence_metric = molcopa_data.max(axis=0) # shape: (height, width)
        
    # find the class index (0-based) with the highest probability
    # the result of argmax is 0-based index, while land cover classes are usually 1-based (corresponding to band numbers)
    # so we need to add 1 at the end
    max_class_index = molcopa_data.argmax(axis=0) # max_class_index shape: (height, width)
    land_cover_class = code_map[max_class_index]
    
    return land_cover_class, confidence_metric

def strategy_entropy(molcopa_data: ma.MaskedArray, 
                            count_data: ma.MaskedArray, 
                            **kwargs):
    """
    Strategy: Entropy-based Filtering (considering uncertainty) The smaller the entropy, the more concentrated the probability distribution and the lower the uncertainty. This strategy can handle the case like prob = [0.51, 0.49]

    Return
    - land_cover_class (np.ndarray): based on the argmax of molcopa data
    - confidence_metric (np.ma.MaskedArray): 1 - Normalized_Entropy (certainty index).
            1.0 indicates complete certainty (p=1.0), 0.0 indicates complete uncertainty (uniform distribution).
    """
    print("  -> Executing 'entropy' strategy.")
    code_map = kwargs.get('code_map')
    if code_map is None:
        raise ValueError("Internal error: 'code_map' was not provided to strategy.")
    k_bands = molcopa_data.shape[0]
    if k_bands < 2:
        print("  -> Warning: Entropy calculation with < 2 bands is trivial.")
    # Prepare a minimum for log(0) calculation
    epsilon = np.finfo(molcopa_data.dtype).eps
    p_safe = np.ma.clip(molcopa_data, epsilon, 1.0)
    
    # Calculate Entropy: H = -sum(p * log2(p))
    entropy = -np.ma.sum(p_safe * np.ma.log2(p_safe), axis=0)
    
    # Standardize Entropy
    max_entropy = np.log2(k_bands)
    # Avoid division by zero (if k_bands=1)
    normalized_entropy = entropy / max_entropy if max_entropy > 0 else np.ma.zeros_like(entropy)
    
    # Confidence Index = 1 - Normalized Entropy (i.e. "Certainty")
    confidence_metric = 1.0 - normalized_entropy
    
    # The land cover class is still determined by the maximum probability
    max_class_index = molcopa_data.argmax(axis=0)
    land_cover_class = code_map[max_class_index]

    return land_cover_class, confidence_metric

def strategy_margin(molcopa_data: ma.MaskedArray, 
                    count_data: ma.MaskedArray, 
                    **kwargs):
    """
    Strategy: Maximum Probability Difference
    - land_cover_class: based on the maximum probability
    - confidence_metric: p_max - p_second_max (Margin of victory). The higher the value, the greater the separability.
    """
    print("  -> Executing 'margin' strategy.")
    code_map = kwargs.get('code_map')
    if code_map is None:
        raise ValueError("Internal error: 'code_map' was not provided to strategy.")
    k_bands = molcopa_data.shape[0]
    if k_bands < 2:
        raise ValueError("Strategy 'margin' requires at least 2 bands (classes) to calculate a difference.")
        
    # 1. Sort probabilities along the band axis (ascending order)
    p_sorted = np.ma.sort(molcopa_data, axis=0)
    
    # 2. Get the maximum probability and the second-max probability
    p_max = p_sorted[-1, :, :]
    p_second_max = p_sorted[-2, :, :]
    
    # 3. confidence metric = difference between probabilities
    confidence_metric = p_max - p_second_max
    
    # 4. The land cover class is still determined by the maximum probability
    max_class_index = np.ma.argmax(molcopa_data, axis=0)
    land_cover_class = code_map[max_class_index]
    
    return land_cover_class, confidence_metric

# ==============================================================================
#  CONSTRAINTS FUNCTIONS
# ==============================================================================
def basic_constraints(confidence_metric, count_data, min_datasets, min_confidence_threshold):
    # Condition 1: Number of datasets
    mask_datasets = count_data >= min_datasets
    # Condition 2: confidence threshold
    # NOTE: this should be greater, not greater and equal
    mask_confidence = confidence_metric > min_confidence_threshold
    # Final mask
    final_mask = mask_datasets & mask_confidence & (~confidence_metric.mask)
    return final_mask

def mix_overall_maximum_strategies_constraints(confidence_metric, count_data, min_datasets, min_confidence_threshold):
    """
    Combine constraints to generate final mask.

    final_mask is True when:
        (1) count_data >= min_datasets AND confidence_metric > min_confidence_threshold
        OR
        (2) count_data == 2 AND confidence_metric == 1

    Args:
        confidence_metric (ndarray): confidence metric array (float or int)
        count_data (ndarray): number of datasets per pixel
        min_datasets (int): minimum number of datasets required
        min_confidence_threshold (float): confidence threshold

    Returns:
        ndarray(bool): final boolean mask
    """
    cond1 = (count_data >= min_datasets) & (confidence_metric > min_confidence_threshold)
    cond2 = (count_data == 2) & (confidence_metric == 1)

    logical_mask = cond1 | cond2
    final_mask = logical_mask & (~confidence_metric.mask)
    return final_mask

# ==============================================================================
# CREATE A STRATEGY REGISTRY (A simple dictionary)
# ==============================================================================
STRATEGIES = {
    'maximum': {"strategy_func": strategy_maximum_probability, "constraint_func": basic_constraints},
    'mix_overall_maximum': {"strategy_func": strategy_maximum_probability, "constraint_func": mix_overall_maximum_strategies_constraints},
    'entropy':  {"strategy_func": strategy_entropy, "constraint_func": basic_constraints},
    'margin':  {"strategy_func": strategy_margin, "constraint_func": basic_constraints},
}
    
# ==============================================================================
# CREATE LAND COVER MAP WITH STRATEGY-AWARE FOR SINGLE FILE
# ==============================================================================

def create_land_cover_map(molcopa_path, count_path, output_path, 
                          min_datasets, min_confidence_threshold, nodata_value=consts.DEFAULT_TARGET_NO_DATA,
                          strategy_name='maximum', **strategy_kwargs):
    """
    Create land cover map based on given strategy.
    """
    if strategy_name not in STRATEGIES:
        raise ValueError(f"Unknown strategy: '{strategy_name}'. Available strategies: {list(STRATEGIES.keys())}")

    # Get specific strategy function
    strategy_info = STRATEGIES[strategy_name]
    strategy_func = strategy_info['strategy_func']
    constraint_func = strategy_info['constraint_func']

    with rasterio.open(molcopa_path) as molcopa_src, rasterio.open(count_path) as count_src:
        # data load and checking
        if molcopa_src.profile['transform'] != count_src.profile['transform'] or \
           molcopa_src.height != count_src.height or molcopa_src.width != count_src.width:
            raise ValueError("MOLCOPA and counting map is not aligned in terms of spatial information.")
    
        # construct index -> land class code mapping
        code_map_array = _build_code_map_from_metadata(
            molcopa_src.descriptions,
            consts.MOLCA_Label_Codes
        )
        
        strategy_kwargs['code_map'] = code_map_array
        
        molcop_data = molcopa_src.read(masked=True)
        count_data = count_src.read(1, masked=True)

        print(f"Applying strategy: '{strategy_name}'...")
        land_cover_class, confidence_metric = strategy_func(molcop_data, count_data, **strategy_kwargs)
        
        print("Applying constraints ...")
        final_mask = constraint_func(confidence_metric, count_data, min_datasets, min_confidence_threshold)

        # --- Generate and save the output ---
        output_data = np.full(count_data.shape, nodata_value, dtype=np.uint8)
        output_data[final_mask] = ma.filled(land_cover_class[final_mask], fill_value=nodata_value)
        
        profile = molcopa_src.profile
        profile.update(dtype=rasterio.uint8, count=1, compress='lzw', nodata=nodata_value)
        with rasterio.open(output_path, 'w', **profile) as dst:
            dst.write(output_data, 1)
            dst.write_colormap(1, consts.MOLCA_Legend_Colormap)
            
    print(f"The land cover map generated based {strategy_name} is saved to {output_path}!")

# ==============================================================================
# File Handler & Entry Point
# ==============================================================================
@only_timing
def process_land_cover_from_source(molcop_source_path, count_path, output_path, 
                                   min_datasets, min_confidence_threshold, 
                                   strategy_name, nodata_value=consts.DEFAULT_TARGET_NO_DATA,
                                   **strategy_kwargs):
    """
    """
    if molcop_source_path.lower().endswith('.tar.gz'):
        print(f"The input file is a compressed file: {molcop_source_path}")
        with tempfile.TemporaryDirectory() as temp_dir:
            with tarfile.open(molcop_source_path, 'r:gz') as tar:
                tar.extractall(path=temp_dir, filter='fully_trusted')
            
            tif_files = glob.glob(os.path.join(temp_dir, 'MOLCOPA_*.tif'), recursive=False)
            if not tif_files:
                raise FileNotFoundError(f"No .tif file in the uncompressed file: {molcop_source_path}")
            
            extracted_molcopa_path = tif_files[0]
            
            # handle count file
            if count_path.lower().endswith('.tar.gz'):
                with tarfile.open(count_path, 'r:gz') as tar:
                    tar.extractall(path=temp_dir, filter='fully_trusted')
                tif_files = glob.glob(os.path.join(temp_dir, 'MOLCOPA_*_mcm_count.tif'), recursive=False)
                if not tif_files:
                    raise FileNotFoundError(f"No count.tif file in the uncompressed file: {count_path}")
                count_path = tif_files[0]
            
            print(f"Find uncompressed molcopa file ({extracted_molcopa_path}) and count file ({count_path})")
                
            create_land_cover_map(
                molcopa_path=extracted_molcopa_path,
                count_path=count_path,
                output_path=output_path,
                min_datasets=min_datasets,
                min_confidence_threshold=min_confidence_threshold,
                nodata_value=nodata_value,
                strategy_name=strategy_name,
                strategy_kwargs=strategy_kwargs,
            )

    elif molcop_source_path.lower().endswith(('.tif', '.tiff')):
        print(f"The input file is a TIFF file: {molcop_source_path}")
        create_land_cover_map(
            molcopa_path=molcop_source_path,
            count_path=count_path,
            output_path=output_path,
            min_datasets=min_datasets,
            min_confidence_threshold=min_confidence_threshold,
            nodata_value=nodata_value,
            strategy_name=strategy_name,
            **strategy_kwargs
        )
    else:
        raise ValueError(f"Unsupport file format: {molcop_source_path}. Only .tif or .tar.gz file is allowed")

    print(f"Finished! Output file is saved in {output_path}")
  
# ==============================================================================
# Batch Processing Function
# ==============================================================================
def batch_process_directory(input_dir, count_dir, output_dir, molcopa_pattern, 
                            count_naming_rule, only_tids, **kwargs):
    """
    [Batch function] Processes all matching files in a directory.

    Parameters:
    - input_dir (str): Directory containing MOLCOPA source files (.tif or .tar.gz).
    - count_dir (str): Directory containing corresponding count raster files.
    - output_dir (str): Directory to save the results.
    - molcopa_pattern (str): Glob pattern used to search for MOLCOPA files in input_dir (e.g., '*_molcop.tif').
    - count_naming_rule (function): A function that takes a MOLCOPA file name as input and returns the corresponding count file name.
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
            count_filename = count_naming_rule(base_name)
            count_path = os.path.join(count_dir, count_filename)
            
            # Create name of output file
            strategy_name = kwargs.get('strategy_name')
            if strategy_name is None: raise ValueError("Strategy name should be offered.")
            
            min_datasets, min_confidence_threshold = kwargs.get('min_datasets'), kwargs.get('min_confidence_threshold')
            output_filename = f"{base_name.replace('.tif.tar.gz', '')}_label_{strategy_name}_{min_datasets}_{min_confidence_threshold}.tif"
            current_output_dir = os.path.join(output_dir, f"{strategy_name}_{min_datasets}_{min_confidence_threshold}")
            os.makedirs(current_output_dir, exist_ok=True)
            output_path = os.path.join(current_output_dir, output_filename)
            

            # 2. Check if count file exists
            if not os.path.exists(count_path):
                print(f"  -> Error: Cannot find corresponding count file: {count_path}. Skip it.")
                fail_count += 1
                continue
            
            print(f"  -> Corresponding count file: {count_path}")
            print(f"  -> The output file will be saved to {output_path}")

            # 3. process single file
            process_land_cover_from_source(
                molcop_source_path=molcopa_path,
                count_path=count_path,
                output_path=output_path,
                **kwargs
            )
            print(f"  -> Process successfully!")
            success_count += 1

        except Exception as e:
            print(f"  -> !!! Process fail: {os.path.basename(molcopa_path)} !!!")
            print(f"  -> Error information: {e}")
            fail_count += 1
            continue

    print("\n--- Batch processing finishes.---")
    print(f"Succeed: {success_count} ")
    print(f"Fail/Skip: {fail_count}")

# --- Usage Example ---
if __name__ == '__main__':
    
    # --- 1. Configuration ---
    MAX_WORKER = 4
    # in windows
    INPUT_DIRECTORY = r'D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCOPA\Africa_2019\Tiffs'
    COUNT_DIRECTORY = r'D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCOPA\Africa_2019\Tiffs'
    OUTPUT_DIRECTORY = r'D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCOPA\Africa_2019\LandCover'
    # in mac
    #INPUT_DIRECTORY = r"/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Static_products_processing/MOLCOPA/Africa_2019/Tiffs"
    #COUNT_DIRECTORY = r"/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Static_products_processing/MOLCOPA/Africa_2019/Tiffs"
    #OUTPUT_DIRECTORY = r"/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Static_products_processing/MOLCOPA/Africa_2019/LandCover"

    # Define the pattern of MOLCOPA file name
    MOLCOP_FILE_PATTERN = r"^MOLCOPA_[a-zA-Z0-9]+\.tif\.tar\.gz$"
    
    # Define TIDs
    ONLY_TIDS = ['33NWH', '33NWJ', '34NBN', '34NBP', '34NCN', '34NDL', '34NDM', '34NEN', '34NFN', '34PDQ', '34PFS', '34PGS', '35NQA', '35NQB', '35NRA', '35NRB', '37NGC', '37NGD', '37NHD', '38NKJ']

    # Define how to infer the name of count file based on the name of MOLCOPA
    def get_count_filename(molcop_name):
        return molcop_name.replace('.tif.tar.gz', '_extra.tar.gz')

    # --- 2. Strategy parameters setting---
    min_confidence_threshold_list = [ 0.67]#[0, 0.5, 0.6, 0.67, 0.7, 0.8, 0.9]
    for min_confidence_threshold in min_confidence_threshold_list:
        processing_params = {
            'min_datasets': 3,
            'min_confidence_threshold': min_confidence_threshold,
            'strategy_name': 'mix_overall_maximum',#'maximum',
            'nodata_value': consts.DEFAULT_TARGET_NO_DATA
        }
        print(f"{Fore.CYAN}PROCESSING PARAMS: {processing_params}{Style.RESET_ALL}")
        # --- 3. Run batch ---
        batch_process_directory(
            input_dir=INPUT_DIRECTORY,
            count_dir=COUNT_DIRECTORY,
            output_dir=OUTPUT_DIRECTORY,
            molcopa_pattern=MOLCOP_FILE_PATTERN,
            count_naming_rule=get_count_filename,
            only_tids = ONLY_TIDS,
            **processing_params  #kwargs
        )