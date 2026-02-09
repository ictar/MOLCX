############ TOTEST Method 1: Based on Co-occurrence Matrix (using rasterio )############
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from pathlib import Path

import math
import pandas as pd
import numpy as np

from utils.raster import align_two_rasters
from utils.process_bar import print_progress_bar

# helper function
def lm_cocm_between_two_tile_raw_helper(cc_matrix, tile1_path, tile2_path, tile1_band, tile2_band, map1_nodata:list, map2_nodata:list, update_func):

    # Align the tiles to the same CRS, resolution, and extent
    data1, data2, nodata1, nodata2 = align_two_rasters(tile1_path, tile2_path, tile1_band, tile2_band)
    print(f"Aligning tiels finish. Nodata for tile 1 is {nodata1} ({map1_nodata}) and Nodata for tile 2 is {nodata2} ({map2_nodata})")
    
    if nodata1 is None:
        nodata1 = map1_nodata if len(map1_nodata) != 0 else None
    else:
        nodata1 = [nodata1] + map1_nodata
    if nodata2 is None:
        nodata2 = map2_nodata if len(map2_nodata) != 0 else None
    else:
        nodata2 = [nodata2] + map2_nodata
    # Update the co-occurrence matrix with the current aligned tiles
    cc_matrix = update_func(cc_matrix, data1, data2, nodata1, nodata2)
        
    return cc_matrix

# brute force updating
CHUNK_SIZE = os.environ.get('LM_CHUNK_SIZE', 2**15)
def update_cocm_raw(cc_matrix, data1, data2, nodata_values1, nodata_values2, chunk_size=CHUNK_SIZE):
    """
    Updates the co-occurrence matrix for two aligned tiles, considering multiple nodata values.
    
    Parameters:
    - data1, data2: 2D numpy arrays representing the aligned tiles from two maps.
    - cc_matrix: pandas DataFrame to update with co-occurrence counts.
    - nodata_values1: List of nodata values for tile1.
    - nodata_values2: List of nodata values for tile2.
    - chunk_size: Size of the chunks to process at a time.
    """
    # check if the maps have the same shape
    assert data1.shape == data2.shape, "Maps must have the same shape."
    
    if cc_matrix is None:
        cc_matrix = pd.DataFrame()

    # filter nodata
    # Convert nodata values to sets for efficient lookups
    nodata_values1 = set(nodata_values1) if nodata_values1 is not None else set()
    nodata_values2 = set(nodata_values2) if nodata_values2 is not None else set()
    
    # Get the shape of the tiles
    rows, cols = data1.shape
    # Process tiles in chunks
    row_chunk_size, col_chunk_size = chunk_size, chunk_size
    if chunk_size <= 0:
        row_chunk_size, col_chunk_size = rows, cols
    idx, total = 0, (rows//row_chunk_size)*(cols//col_chunk_size)
    for row_start in range(0, rows, row_chunk_size):
        for col_start in range(0, cols, col_chunk_size):
            # Define the chunk boundaries
            row_end = min(row_start + row_chunk_size, rows)
            col_end = min(col_start + col_chunk_size, cols)

            # Extract the chunk
            chunk1 = data1[row_start:row_end, col_start:col_end]
            chunk2 = data2[row_start:row_end, col_start:col_end]

            # Flatten the chunk
            flat_chunk1 = chunk1.ravel()
            flat_chunk2 = chunk2.ravel()

            # Filter out pairs where either value is in the respective nodata set
            valid_indices = [(v1 not in nodata_values1) and (v2 not in nodata_values2)
                             for v1, v2 in zip(flat_chunk1, flat_chunk2)]
            valid_chunk1 = flat_chunk1[valid_indices]
            valid_chunk2 = flat_chunk2[valid_indices]

            # Update the co-occurrence matrix
            for value1, value2 in zip(valid_chunk1, valid_chunk2):
                # if the val(class) not in the co-occurence matrix, add it
                if value1 not in cc_matrix.index:
                    cc_matrix.loc[value1,:] = 0
                if value2 not in cc_matrix.columns:
                    cc_matrix.loc[:, value2] = 0
                # update value
                cc_matrix.loc[value1, value2] += 1
        
            idx += 1
            print_progress_bar(idx, total, prefix="[Update Co-occurrence Matrix] Progress:")
            
    # Fill missing values with 0
    cc_matrix.fillna(0, inplace=True)
    return cc_matrix

# using rasterio + brue force updating
def lm_cocm_between_two_tile_raw(cc_matrix, tile1_path, tile2_path, tile1_band, tile2_band, map1_nodata, map2_nodata):

    return lm_cocm_between_two_tile_raw_helper(cc_matrix, tile1_path, tile2_path, tile1_band, tile2_band, map1_nodata, map2_nodata, update_cocm_raw)
