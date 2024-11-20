############ Method 1: Based on Co-occurrence Matrix ############
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import pandas as pd
import numpy as np

from clsfied_ref_matcher import classified_reference_matcher
from utils.timing import timing
from utils.path import make_sure_dir_exist
from utils.raster import align_tiles
from utils.process_bar import print_progress_bar

from lm_utils import global_matching_consensus_graph_based, load_legends
from lm_config import *

def update_co_occurrence_matrix(cc_matrix, data1, data2, nodata_values1, nodata_values2):
    """
    Updates the co-occurrence matrix for two aligned tiles, considering multiple nodata values.
    
    Parameters:
    - data1, data2: 2D numpy arrays representing the aligned tiles from two maps.
    - cc_matrix: pandas DataFrame to update with co-occurrence counts.
    - nodata_values1: List of nodata values for tile1.
    - nodata_values2: List of nodata values for tile2.
    """
    # check if the maps have the same shape
    assert data1.shape == data2.shape, "Maps must have the same shape."
    
    if cc_matrix is None:
        cc_matrix = pd.DataFrame()

    # filter nodata
    # Convert nodata values to sets for efficient lookups
    nodata_values1 = set(nodata_values1) if nodata_values1 is not None else set()
    nodata_values2 = set(nodata_values2) if nodata_values2 is not None else set()
    valid_mask = (~np.isin(data1, nodata_values1)) & (~np.isin(data2, nodata_values2))
    data1_valid = data1[valid_mask]
    data2_valid = data2[valid_mask]

    # Count occurrences of each class pair and update the matrix
    unique_pairs = pd.DataFrame({
        'class_map1': data1_valid.flatten(),
        'class_map2': data2_valid.flatten()
    }).value_counts().reset_index(name='count')

    # Update the co-occurrence matrix with the counts
    for _, row in unique_pairs.iterrows():
        class1, class2, count = row['class_map1'], row['class_map2'], row['count']
        # if the class not in the co-occurence matrix, add it
        if class1 not in cc_matrix.index:
            cc_matrix.loc[class1, :] = 0
        if class2 not in cc_matrix.columns:
            cc_matrix.loc[:, class2] = 0
        # update value
        cc_matrix.loc[class1, class2] += count
    return cc_matrix
            
def normalize_matrix(matrix):
    return matrix.div(matrix.sum(axis=1), axis=0)

@timing
def lm_cocm_between_two_mapset(mapinfo1, mapinfo2, save_dir):
    # load all tifs  in tow mapsets and generate a list of matching pair
    tile_match_df = classified_reference_matcher(mapinfo1['tif_dir'], mapinfo2['tif_dir'], dst_csv=None, dst_file=None, clsfied_column_name=f'{mapinfo1['name']}_location', geo_column_name='geometry', ref_column_name=f'{mapinfo2['name']}_location')
    tile_pairs = list(zip(tile_match_df[f'{mapinfo1['name']}_location'], tile_match_df[f'{mapinfo2['name']}_location']))
    map1_legend = load_legends(mapinfo1["legend_path"])
    map2_legend = load_legends(mapinfo2["legend_path"])

    print(f"Calculating Co-occurrence between Map ({mapinfo1['name']}) and Map ({mapinfo2['name']}):")
    cc_matrix = pd.DataFrame()
    for idx, (tile1_path, tile2_path) in enumerate(tile_pairs):
        # Align the tiles to the same CRS, resolution, and extent
        data1, data2, nodata1, nodata2 = align_tiles(tile1_path, tile2_path, mapinfo1.get('band', 1), mapinfo2.get('band', 1))
        
        # Update the co-occurrence matrix with the current aligned tiles
        cc_matrix = update_co_occurrence_matrix(cc_matrix, data1, data2, [nodata1]+mapinfo1.get('nodatas', []), [nodata2]+mapinfo2.get('nodatas', []))
        print_progress_bar(idx+1, len(tile_pairs), prefix="[Update Co-occurrence Matrix]")
    # Maximum likelihood matching
    mapping1 = cc_matrix.idxmax(axis=1) # find the best match for each class in Map 1
    mapping2 = cc_matrix.idxmax(axis=0) # find the best match for each class in Map 2
    # Filter mutual matches were each class is the other's best match
    mutual_matches = [
        {
            f"{mapinfo1['name']}_Class_Code": class1,
            f"{mapinfo1['name']}_Label": map1_legend.get(class1),
            f"{mapinfo2['name']}_Class_Code": class2,
            f"{mapinfo2['name']}_Label": {map2_legend.get(class2)},
            "Similarity_Score": 0, # Not saved yet
        }
        for class1, class2 in mapping1.items() if mapping2[class2] == class1
    ]
    
    #print(f"Maximum likelihood matching result:{mapping}")
    # update names
    cc_matrix.index.name = mapinfo1['name']
    cc_matrix.columns.name = mapinfo2['name']
    cc_matrix = cc_matrix.rename(index=map1_legend, columns=map2_legend)

    # save result
    make_sure_dir_exist(save_dir)
    cc_matrix.to_csv(os.path.join(save_dir, f"{mapinfo1['name']}_{mapinfo2['name']}_co_occurrence_matrix.csv"))
    
    mapping_df = pd.DataFrame({
        mapinfo1['name']: mapping1.index.map(map1_legend),
        f"matched_{mapinfo2['name']}": mapping1.map(map2_legend),
    })
    #print(f"Legend Mapping based on the maximum likelihood is : {mapping_df}")
    mapping_df.to_csv(os.path.join(save_dir, f"{mapinfo1['name']}_{mapinfo2['name']}_mapping_result_ccm.csv"), index=False)
    
    mapping_df = pd.DataFrame({
        mapinfo2['name']: mapping2.index.map(map2_legend),
        f"matched_{mapinfo1['name']}": mapping2.map(map1_legend),
    })
    #print(f"Legend Mapping based on the maximum likelihood is (Reversed): {mapping_df}")
    mapping_df.to_csv(os.path.join(save_dir, f"{mapinfo2['name']}_{mapinfo1['name']}_mapping_result_ccm.csv"), index=False)
    # mutual result
    pd.DataFrame(mutual_matches).to_csv(os.path.join(save_dir, f"{mapinfo2['name']}_{mapinfo1['name']}_mut_mapping_result_ccm.csv"), index=False)

    return mutual_matches


@timing
def legends_matcher_based_on_cooccurrence_matrix(map_list, res_dir):
    """matching lenged between multiple LULC maps based on co-occurrence matrix

    Args:
        map_list (list): list of map info, including map name, map tif path, map legend path and map nodata list
    """
    print(f"""Legend Matcher based on Co-occurrence matrix using total {len(map_list)} maps. Results will be saved to {res_dir}""")
    # Dictionary to store pairwise matches
    pairwise_matches = {}
    num_maps = len(map_list)
    # calculate the cooccurrence matrix for each pair and find the max links
    for i in range(num_maps):
        for j in range(i+1, num_maps):
            map1, map2 = map_list[i], map_list[j]
            # Perform bidirectional matching
            pairwise_matches[(map1['name'], map2['name'])] = lm_cocm_between_two_mapset(map1, map2, res_dir)
            
    # graph-based matching consensus
    global_matching_consensus_graph_based(pairwise_matches,
        os.path.join(res_dir, "legend_matching_graph_ccm.gexf"),
        os.path.join(res_dir, "global_legend_matching_groups_ccm.csv")
    )
 
if __name__ == '__main__':
    map_list = [m for m in Map_List if m.get('tif_dir')]
    legends_matcher_based_on_cooccurrence_matrix(map_list, CM_Result_Dir)