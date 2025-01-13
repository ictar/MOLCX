############ TOTEST Method 1: Based on Co-occurrence Matrix (using GRASS GIS)############
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from pathlib import Path

import grass.script as gs

import pandas as pd
import numpy as np

from utils.raster_grass import safe_import_tif_to_grass

def lm_cocm_between_two_tile_grass(cc_matrix, tile1_path, tile2_path, tile1_band, tile2_band, map1_nodata, map2_nodata, region=None):
    """
    Calculate the co-occurrence matrix between two raster maps in GRASS GIS, excluding NoData values.
    Dynamically adjusts the multiplier based on the maximum value of map2.

    Parameters:
        map1 (str): Name of the first raster map.
        map2 (str): Name of the second raster map.
        map1_nodata (list or int/float, optional): List of NoData values for the first raster map.
        map2_nodata (list or int/float, optional): List of NoData values for the second raster map.
        region (str, optional): GRASS region to set for computation.

    Returns:
        pd.DataFrame: Co-occurrence matrix as a Pandas DataFrame.
    """
    if cc_matrix is None:
        cc_matrix = pd.DataFrame(dtype=np.float64) # to avoid overflow

    imported_tile1 = Path(tile1_path).stem + f"_band{tile1_band}_grass"
    imported_tile2 = Path(tile2_path).stem + f"_band{tile2_band}_grass"
    cross_map_name = f"cross_{imported_tile1}_{imported_tile2}"
    # try to search
    cross_maps = list(gs.parse_command("g.list", type="raster", pattern=cross_map_name).keys())
    if len(cross_maps) == 0: # not handle before
        # import tiffs
        safe_import_tif_to_grass(tile1_path, imported_tile1, tile1_band)
        safe_import_tif_to_grass(tile2_path, imported_tile2, tile2_band)

        # Align the computation region
        if region:
            gs.run_command('g.region', raster=imported_tile1, region=region)
        else:
            gs.run_command('g.region', raster=imported_tile1)

        # create a cross-map raster with the values of both maps combined
        gs.run_command('r.cross', input=[imported_tile1, imported_tile2], output=cross_map_name, overwrite=True, flags='z')
    else:
        print(f"Use exist cross map: {cross_maps}")

    # calculate the co-occurence matrix
    stats_output = gs.read_command('r.stats', flags='cln', input=cross_map_name, separator=',')
    print(f"Stats output:", stats_output)
    # parse the stats and update the co-occurrence matrix
    stats_lines = stats_output.strip().split('\n')
    for line in stats_lines:
        parts = line.split(',')
        if len(parts) < 3: continue
        label_map1, label_map2 = parts[1].split(';')
        value_map1 = int(label_map1.strip().split(' ')[-1])
        value_map2 = int(label_map2.strip().split(' ')[-1])
        count = int(parts[2])

        # skip the nodata
        if (map1_nodata and value_map1 in map1_nodata) or (map2_nodata and value_map2 in map2_nodata): continue

        # Ensure that both row and column indices exist
        if value_map1 not in cc_matrix.index:
            cc_matrix.loc[value_map1,:] = 0
        if value_map2 not in cc_matrix.columns:
            cc_matrix.loc[:, value_map2] = 0

        # update value
        cc_matrix.loc[value_map1, value_map2] += count
    
    # Fill missing values with 0
    cc_matrix.fillna(0, inplace=True)
    
    return cc_matrix
