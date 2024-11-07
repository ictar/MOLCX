'''
 * @author QiongjieX
 * @email qiongjie.xu@polimi.it
 * @create date 2024-07-10 14:52:11
 * @modify date 2024-07-10 14:52:11
 * @desc MOLCA generation
'''
from grass.script import run_command, parse_command
import os
import numpy as np 
import pandas as pd
from utils import timing
import validator
from data_harmonization import *


def molcx_generator(rr_matcher_fpath, clsfied_rec_rule, ref_rec_rules, map_generator, map_generator_params, clsfied_column_name='CCI_location', ref_column_name='Existing_data_location', stat_dir=None, only_tiles=None):
    """MOLCX creation based on the reference datasets. Written based on "CINECA_processing_and_data\\Static_products_processing\MOLCA_only_Amazon\\MOLCA_creation_and_accuracy_assessment.py" in Phase 1. 

    Args:
        rr_matcher_fpath (str): csv file path to the tile matching result
        clsfied_rec_rule (str): reclassification rule file path which converts the legend of classfied data to MOLCA legend
        ref_rec_rules (str): reclassification rule file folder path which converts the legends of reference data to MOLCA legend
        map_generator (function): a function to generate the required map. the signature of this function is `map_generator(tile_id, list_of_EDnamesper_tile, **kwgs)`. It returns (1) `ok` which indicates if there is agreement (2) a list of map name which are generated in the process and the final element in this list means the final map
        map_generator_params (dict): extra parameters dict for map_generator
        clsfied_column_name (str, optional): column name of the classified data in the macher file. Defaults to 'CCI_location'.
        ref_column_name (str, optional): column name of the reference data in the matcher file. Defaults to 'Existing_data_location'.
        stat_dir (str, optional): path to save the static information. None means that the error matrix generation will skip. Defaults to None.
        only_tiles (int|string|list|None): tiles that required to handle. None means no restriction, that is, handle every tile; if a number is given, it indicates the number of tiles to be handled; if a string is given, it means only the tile id this parameter indicates will be handled; if a list is given, it means only the tile ids included in this parameter will be handle.
    """    
    datasets_all=pd.read_csv(rr_matcher_fpath)
    clsfied_unique_values=datasets_all[clsfied_column_name].unique()

    # storing the tiels without agreement
    tiles_with_no_agreement = []
    used_datasets_unique = set()
    used_datasets = []
    for idx, clsfied_unique in np.ndenumerate(clsfied_unique_values):
        #extract only tif file name
        clsfied_tif_name=clsfied_unique.split("/")[-1][0:-4]
        #split name and get the meaning of peaces
        region = clsfied_tif_name.split("-")[6]
        tile_id = clsfied_tif_name.split("-")[7]
        year_satel = clsfied_tif_name.split("-")[10]
        if stat_dir is not None and os.path.exists(f"{stat_dir}{tile_id}.csv"):
            continue
        
        # PreCheck
        if only_tiles is not None:
            if isinstance(only_tiles, int) and idx[0]>only_tiles:
                print(f"Break because now we are going to handle #{idx[0]+1} tile, but only #{only_tiles} tiles are required to handle.")
                break
            elif isinstance(only_tiles, str) and tile_id != only_tiles:
                continue
            elif isinstance(only_tiles, list) and tile_id not in only_tiles:
                continue
                
        # Step: Data Harmonization for classified dataset
        rec_clsfied_name = "R_"+clsfied_tif_name+"_to_CP"
        simple_data_harmonization(clsfied_unique, clsfied_tif_name, rec_clsfied_name, clsfied_rec_rule)
    
        # Step: Data Harmonization for reference datasets
        ref_dataset_per_tile=datasets_all.loc[datasets_all[clsfied_column_name]==clsfied_unique]
        ref_dataset_per_tile=ref_dataset_per_tile[[ref_column_name, 'layer']]
        ref_ds_unique_values=ref_dataset_per_tile['layer'].unique()
        for ref_ds_unique in ref_ds_unique_values:
            ref_ds_tiles=ref_dataset_per_tile.loc[ref_dataset_per_tile['layer']==ref_ds_unique]
            batch_data_harmonization(
                ref_ds_unique, ref_ds_tiles, clsfied_tif_name,
                f"{region}_{year_satel}_{ref_ds_unique}_{tile_id}_M",
                f"{region}_{year_satel}_{ref_ds_unique}_{tile_id}_M_R",
                f"{ref_rec_rules}{ref_ds_unique}.txt"
            )

        run_command("g.region", raster=clsfied_tif_name)
        pattern=region+"*"+tile_id+"_M_R"
        EDs_per_tile=list(parse_command("g.list", type="raster", pattern=pattern).keys())
        print(EDs_per_tile)
        # by now, all data have been reclassified to MOLCX legend.
        # let's generate MOLCX!
        ok, map_names = map_generator(
                tile_id, 
                EDs_per_tile,
                map_generator_params
            )
        if not ok:
            tiles_with_no_agreement.append(tile_id)    
       
        if stat_dir is not None:
            # validation
            validator.error_matrix(
                (rec_clsfied_name, map_names[-1]),
                os.path.join(stat_dir, "EMs"),
                tile_id
            )
            # TODO record existing datasets used, aka, ref_ds_unique_values
            used_datasets_unique.update(ref_ds_unique_values)
            ud = {ele: 1 for ele in ref_ds_unique_values}
            ud['tile_id'] = tile_id
            used_datasets.append(ud)

    if stat_dir:
        used_datasets_df = pd.DataFrame(used_datasets)
        used_datasets_df.to_csv(os.path.join(stat_dir, "dataset_used.csv"))
        
    return tiles_with_no_agreement

