############ Method 1: Based on Co-occurrence Matrix ############
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from pathlib import Path

import json
import pandas as pd

from clsfied_ref_matcher import classified_reference_matcher
from utils.timing import only_timing
from utils.path import make_sure_dir_exist

from lm_utils import global_matching_consensus_graph_based, parse_args, load_legends, generate_bidirectional_matches_between_two_map
import lm_config as lmcfg

from lm_cooccurrence_matrix_raw import lm_cocm_between_two_tile_raw
from lm_cooccurrence_matrix_grass import lm_cocm_between_two_tile_grass

CHUNK_SIZE = os.environ.get('LM_CHUNK_SIZE', 2**15)

CM_Env_Mode_Funcs = {
    'RAW': lm_cocm_between_two_tile_raw,
    'GRASS': lm_cocm_between_two_tile_grass,
}

def normalize_co_occurrence_matrix(co_occurrence_matrix, axis=0):
    """
    Normalize the co-occurrence matrix along the specified axis (0 for columns, 1 for rows).
    Args:
    - co_occurrence_matrix: A pandas DataFrame with the co-occurrence values.
    - axis: Axis along which to normalize (0 for columns, 1 for rows).
    
    Returns:
    - normalized_matrix: A pandas DataFrame of the normalized co-occurrence matrix.
    """
    # Normalize by row (axis=1) or column (axis=0) sum
    if axis == 1:
        row_sums = co_occurrence_matrix.sum(axis=1)
        normalized_matrix = co_occurrence_matrix.div(row_sums, axis=0)
    else:  # axis == 0 (normalize columns)
        col_sums = co_occurrence_matrix.sum(axis=0)
        normalized_matrix = co_occurrence_matrix.div(col_sums, axis=1)
    
    normalized_matrix.fillna(0, inplace=True)  # Handle any NaN resulting from rows or columns with zero sum
    return normalized_matrix

@only_timing
def lm_cocm_between_two_mapset(mapinfo1, mapinfo2, save_dir, cal_cocm_2tile_func, skip_cocm_generate=False):
    make_sure_dir_exist(save_dir)
    # load all tifs  in tow mapsets and generate a list of matching pair
    mapname1, mapname2 = mapinfo1['name'], mapinfo2['name']
    tile_match_df = classified_reference_matcher(mapinfo1['tif_dir'], mapinfo2['tif_dir'], dst_csv=os.path.join(save_dir, f"tile_matcher_{mapname1}_{mapname2}.csv"), dst_file=None, clsfied_column_name=f"{mapname1}_location", geo_column_name='geometry', ref_column_name=f"{mapname2}_location")
    tile_pairs = list(zip(tile_match_df[f"{mapname1}_location"], tile_match_df[f"{mapname2}_location"]))
    map1_legend = load_legends(mapinfo1["legend_path"])
    map2_legend = load_legends(mapinfo2["legend_path"])

    # calculate co-occurrence matrix
    print(f"Calculating Co-occurrence between Map ({mapname1}) and Map ({mapname2}):")
    twomap_result_save_path = os.path.join(save_dir, f'{mapname1}_{mapname2}')
    make_sure_dir_exist(twomap_result_save_path)
    cc_matrix_path = os.path.join(twomap_result_save_path, f'{mapname1}_{mapname2}_co_occurrence_matrix.csv')
    ## load existing co-occurrence matrix if available.
    cc_matrix = pd.DataFrame()
    if os.path.exists(cc_matrix_path):
        try:
            cc_matrix = pd.read_csv(cc_matrix_path, index_col = 0)
            # the saved co-occurrence matrix use labels as columns/index, need to convert them into code!
            cc_matrix.index.name, cc_matrix.columns.name = None, None
            cc_matrix = cc_matrix.rename(index={v: k for k, v in map1_legend.items()}, columns={v: k for k, v in map2_legend.items()})
        except Exception as e:
            print(f"Warning: Failed to load existing co-occurrence matrix. Starting with an empty matrix. Error: {e}")
            cc_matrix = pd.DataFrame()
    print(f"Initial state of co-occurrence matrix is {cc_matrix}")
    if skip_cocm_generate:
        print("Skip the generation of co-occurrence matrix")
    else:
        # load progress if available
        progress_path = os.path.join(twomap_result_save_path, f'{mapname1}_{mapname2}_progress.json')
        completed_tiles = set()
        if os.path.exists(progress_path):
            with open(progress_path) as f:
                completed_tiles = set(json.load(f))

        def save_progress(ccm):
            """save progress and co-occurrence matrix"""
            ccm.index.name = mapname1
            ccm.columns.name = mapname2
            ccm = ccm.rename(index=map1_legend, columns=map2_legend)
            ccm.to_csv(cc_matrix_path)
            # the progress should be saved in the last
            with open(progress_path, 'w') as f:
                json.dump(list(completed_tiles), f)
            
        for idx, (tile1_path, tile2_path) in enumerate(tile_pairs):
            print(f"[#{idx+1}/{len(tile_pairs)} Handle tile pair] {Path(tile1_path).stem} v.s. {Path(tile2_path).stem} (chunk_size={CHUNK_SIZE})")
            try:
                # skip tiles that have already been processed
                tile_pair = f"{Path(tile1_path).name}_{Path(tile2_path).name}"
                if tile_pair in completed_tiles:
                    print("They have already been processed last time!")
                    continue
                # calculate for the tile pair
                cc_matrix = cal_cocm_2tile_func(cc_matrix, tile1_path, tile2_path, mapinfo1.get('band', 1), mapinfo2.get('band', 1),mapinfo1.get('nodatas', []), mapinfo2.get('nodatas', []))
                # mark this pair as completed
                completed_tiles.add(tile_pair)
                print(f"[DEBUG] current co-occurrence matrix is", cc_matrix)
                save_progress(cc_matrix)
            except Exception as e:
                print(f'Error procesesing: {e}')
                save_progress(cc_matrix)
                raise
        
    # add in 20250124: drop nodata
    nodata_indexs = [v for v in cc_matrix.index.values if int(v) in mapinfo1.get('nodatas', [])]
    nodata_columns = [v for v in cc_matrix.columns.values if int(v) in mapinfo2.get('nodatas', [])]
    cc_matrix = cc_matrix.drop(index=nodata_indexs, columns=nodata_columns)
    # add in 20250129: drop class code which is not in the legend
    invalid_indexs = [v for v in cc_matrix.index.values if int(v) not in map1_legend]
    invalid_columns = [v for v in cc_matrix.columns.values if int(v) not in map2_legend]
    cc_matrix = cc_matrix.drop(index=invalid_indexs, columns=invalid_columns)
    print(f"nodata index: {nodata_indexs} | nodata columns: {nodata_columns}")
    print(f"invalid_indexs: {invalid_indexs} ({map1_legend.keys()}) | invalid_columns: {invalid_columns} ({map2_legend.keys()})")
    
    # Normalize the co-occurrence matrices
    normalized_matrix_map1_to_map2 = normalize_co_occurrence_matrix(cc_matrix, axis=1)  # Normalize rows
    normalized_matrix_map2_to_map1 = normalize_co_occurrence_matrix(cc_matrix, axis=0)  # Normalize columns

    # Maximum likelihood matching
    matches_map1_to_map2 = []
    matches_map2_to_map1 = []
    map1_class_code_str, map1_class_label_str, map2_class_code_str, map2_class_label_str = f"{mapname1}_Class_Code", f"{mapname1}_Label", f"{mapname2}_Class_Code", f"{mapname2}_Label"
    # For each class in Map 1 (rows), find the class in Map 2 (columns) with the highest normalized co-occurrence
    #print(f"[DEBUG]Normalized matrix: {normalized_matrix_map1_to_map2}")
    for class1 in normalized_matrix_map1_to_map2.index:
        #print(f"For class1 {class1}: {normalized_matrix_map1_to_map2.loc[class1]}\nbest_match_class2: {normalized_matrix_map1_to_map2.loc[class1].idxmax()}")
        best_match_class2 = normalized_matrix_map1_to_map2.loc[class1].idxmax()
        score = normalized_matrix_map1_to_map2.loc[class1, best_match_class2]
        matches_map1_to_map2.append({
            map1_class_code_str: class1,
            map1_class_label_str: map1_legend.get(int(class1)),
            map2_class_code_str: best_match_class2,
            map2_class_label_str: map2_legend.get(int(best_match_class2)),
            'Score': score,
        })
    # For each class in Map 2 (columns), find the class in Map 1 (rows) with the highest normalized co-occurrence
    #print(f"[DEBUG]Normalized matrix: {normalized_matrix_map2_to_map1}\nColumns:{normalized_matrix_map2_to_map1.columns}")
    for class2 in normalized_matrix_map2_to_map1.columns:
        #print(f"For class2 {class2}: {normalized_matrix_map2_to_map1[class2]}\nbest_match_class1: {normalized_matrix_map2_to_map1[class2].idxmax()}")
        best_match_class1 = normalized_matrix_map2_to_map1[class2].idxmax()
        score = normalized_matrix_map2_to_map1.loc[best_match_class1, class2]
        matches_map2_to_map1.append({
            map1_class_code_str: best_match_class1,
            map1_class_label_str: map1_legend.get(int(best_match_class1)),
            map2_class_code_str: class2,
            map2_class_label_str: map2_legend.get(int(class2)),
            'Score': score,
        })

    # Save individual best matches to CSV
    AtoB_map_res_path = os.path.join(save_dir, f"{mapname1}_{mapname2}_mapping_result_com.csv")
    if matches_map1_to_map2: pd.DataFrame(matches_map1_to_map2).to_csv(AtoB_map_res_path, index=False)
    else: pd.DataFrame(matches_map1_to_map2, columns=[map1_class_code_str, map1_class_label_str, map2_class_code_str, map2_class_label_str, "Score"]).to_csv(AtoB_map_res_path, index=False)
    
    BtoA_map_res_path = os.path.join(save_dir, f"{mapname2}_{mapname1}_mapping_result_com.csv")
    if matches_map2_to_map1: pd.DataFrame(matches_map2_to_map1).to_csv(BtoA_map_res_path, index=False)
    else: pd.DataFrame(matches_map2_to_map1, columns=[map2_class_code_str, map2_class_label_str, map1_class_code_str, map1_class_label_str, "Score"]).to_csv(BtoA_map_res_path, index=False)
    
     # bidirectional matches
    bi_matches_df = generate_bidirectional_matches_between_two_map(AtoB_map_res_path, BtoA_map_res_path, mapname1, mapname2, os.path.join(save_dir, f"{mapname1}_{mapname2}_mut_mapping_result_com.csv"))

    return bi_matches_df.to_dict('records')

@only_timing
def legends_matcher_based_on_cooccurrence_matrix(map_list, res_dir, skip_cocm_generate, cal_env_mode='RAW'):
    """matching lenged between multiple LULC maps based on co-occurrence matrix

    Args:
        map_list (list): list of map info, including map name, map tif path, map legend path and map nodata list
    """
    print(f"""Legend Matcher based on Co-occurrence matrix using total {len(map_list)} maps, with calculation mode {cal_env_mode}. Results will be saved to {res_dir}""")
    cal_cocm_2tile_func = CM_Env_Mode_Funcs.get(cal_env_mode, CM_Env_Mode_Funcs['RAW'])
    # Dictionary to store pairwise matches
    pairwise_matches = {}
    num_maps = len(map_list)
    # calculate the cooccurrence matrix for each pair and find the max links
    for i in range(num_maps):
        for j in range(i+1, num_maps):
            map1, map2 = map_list[i], map_list[j]
            # Perform bidirectional matching
            pairwise_matches[(map1['name'], map2['name'])] = lm_cocm_between_two_mapset(map1, map2, res_dir, cal_cocm_2tile_func, skip_cocm_generate)
            
    # graph-based matching consensus
    global_matching_consensus_graph_based(pairwise_matches,
        os.path.join(res_dir, "legend_matching_graph_ccm.gexf"),
        os.path.join(res_dir, "global_legend_matching_groups_ccm.csv")
    )
 

@only_timing
def legends_matcher_based_on_cooccurrence_matrix_specif_maps(map_list, res_dir, specif_maps, skip_cocm_generate, cal_env_mode='RAW'):
    """matching lenged between multiple LULC maps based on co-occurrence matrix

    Args:
        map_list (list): list of map info, including map name, map tif path, map legend path and map nodata list
    """
    print(f"""Legend Matcher based on Co-occurrence matrix using total {len(map_list)} maps, with calculation mode {cal_env_mode}. Results will be saved to {res_dir}""")
    cal_cocm_2tile_func = CM_Env_Mode_Funcs.get(cal_env_mode, CM_Env_Mode_Funcs['RAW'])
    # Dictionary to store pairwise matches
    pairwise_matches = {}
    num_maps = len(map_list)
    # calculate the cooccurrence matrix for each pair and find the max links
    for i in range(num_maps):
        for j in range(i+1, num_maps):
            map1, map2 = map_list[i], map_list[j]
            if map1['name'] not in specif_maps and  map2['name'] not in specif_maps:
                print(f"Skip {map1['name']} and {map2['name']}")
                continue
            # Perform bidirectional matching
            pairwise_matches[(map1['name'], map2['name'])] = lm_cocm_between_two_mapset(map1, map2, res_dir, cal_cocm_2tile_func, skip_cocm_generate)
            
    # graph-based matching consensus
    global_matching_consensus_graph_based(pairwise_matches,
        os.path.join(res_dir, "legend_matching_graph_ccm.gexf"),
        os.path.join(res_dir, "global_legend_matching_groups_ccm.csv")
    )
 

if __name__ == '__main__':
    args = parse_args()
    lmcfg.init_config(args.config)
    map_list = [m for m in lmcfg.Map_List if m.get('tif_dir')]
    skip_cocm_generate = True
    legends_matcher_based_on_cooccurrence_matrix(map_list, lmcfg.CM_Result_Dir, skip_cocm_generate, lmcfg.CM_Env_Mode)
    #legends_matcher_based_on_cooccurrence_matrix_specif_maps(map_list, lmcfg.CM_Result_Dir, ['GL30'], skip_cocm_generate, lmcfg.CM_Env_Mode)