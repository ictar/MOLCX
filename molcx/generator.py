'''
 * @author QiongjieX
 * @email qiongjie.xu@polimi.it
 * @create date 2024-07-10 14:52:11
 * @modify date 2024-07-10 14:52:11
 * @desc MOLCA generation
'''
from grass.script import run_command, parse_command
import os, tempfile, json
from pathlib import Path
import numpy as np 
import pandas as pd
import geopandas as gpd
import shapely

import concurrent
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import cpu_count
from colorama import Fore, Style

from utils.path import make_sure_dir_exist, check_files_exist
from utils.raster_grass import grass_temp_region, grass_dynamic_location
from utils.epsg import get_epsg_from_tileid
from validators.error_matrix import error_matrix
from molcx.preprocess import *
from config import consts
from datasets.CCIHRLC import parse_cci_tif_name

def molcx_generator(rr_matcher_fpath, preprocessors, map_generator, map_generator_params, ed_rec_rules, ref_rec_rule=None, ref_column_name='CCI_location', ed_column_name='Existing_data_location', stat_dir=None, only_tiles=None, **kws):
    parallel_method = kws.get("parallel_method", consts.METHOD_PARALLEL_DS_PER_TILE)
    tiles_with_no_agreement = [] 
    if parallel_method == consts.METHOD_PARALLEL_DS_PER_TILE:
        tiles_with_no_agreement = _parallel_datasets_per_tile(rr_matcher_fpath, preprocessors, map_generator, map_generator_params, ed_rec_rules, ref_rec_rule, ref_column_name, ed_column_name, stat_dir, only_tiles, **kws)
    elif parallel_method == consts.METHOD_PARALLEL_TILES:
        tiles_with_no_agreement = _parallel_tiles(rr_matcher_fpath, preprocessors, map_generator, map_generator_params, ed_rec_rules, ref_rec_rule, ref_column_name, ed_column_name, stat_dir, only_tiles, **kws)
    elif parallel_method == consts.METHOD_PARALLEL_TILES_UTM:
        tiles_with_no_agreement = _parallel_tiles_utm(rr_matcher_fpath, preprocessors, map_generator, map_generator_params, ed_rec_rules, ref_rec_rule, ref_column_name, ed_column_name, stat_dir, only_tiles, **kws)
    elif parallel_method == consts.METHOD_SERIAL:
        tiles_with_no_agreement = _serial(rr_matcher_fpath, preprocessors, map_generator, map_generator_params, ed_rec_rules, ref_rec_rule, ref_column_name, ed_column_name, stat_dir, only_tiles, **kws)
    else:
        raise ValueError(f"Unknown parallel method: {parallel_method}. Please use one of the following: {consts.METHOD_PARALLEL_DS_PER_TILE}, {consts.METHOD_PARALLEL_TILES}, {consts.METHOD_SERIAL}.")
    
    return tiles_with_no_agreement

def ignore_this_ed(ed, ignore_eds):
    for ied in ignore_eds:
        if ied in ed: return True
    return False

def ignore_this_tid(tid:str, existing_tid_list:list, skip_existing:bool=False):
    if not skip_existing: return False # if not skip the existing one, then we cannot ignore this tid.
    
    exist = tid in existing_tid_list
    return exist # if it is exist (value=True), we ignore this tid (value=True)

def save_used_datasets(used_datasets, stat_dir):
    if not stat_dir:
        return
    make_sure_dir_exist(stat_dir)
    dataset_used_file = os.path.join(stat_dir, "dataset_used.csv")
    new_df = pd.DataFrame(used_datasets)
    if os.path.exists(dataset_used_file) and len(used_datasets) > 0:
        try:
            old_df = pd.read_csv(dataset_used_file)
            combined_df = pd.concat([old_df, new_df], ignore_index=True)
            if 'tile_id' in combined_df.columns:
                combined_df = combined_df.drop_duplicates(subset=['tile_id'], keep='last')
            combined_df = combined_df.loc[:, ~combined_df.columns.str.contains('^Unnamed')]
            combined_df.to_csv(dataset_used_file, index=False)
            print(f"Combined and saved dataset_used.csv to {dataset_used_file}")
        except Exception as e:
            print(f"Error combining dataset_used.csv: {e}")
            new_df.to_csv(dataset_used_file, index=False)
    else:
        new_df.to_csv(dataset_used_file, index=False)

def load_no_agreement_tiles(existing_tid_list_file):
    if not existing_tid_list_file:
        return []
    no_agreement_file = str(Path(existing_tid_list_file).parent / "no_agreement_tid_list.txt")
    if os.path.exists(no_agreement_file):
        try:
            with open(no_agreement_file) as f:
                return [line.strip() for line in f if line.strip()]
        except Exception as e:
            print(f"Error loading no_agreement_tid_list.txt: {e}")
    return []

def save_no_agreement_tiles(tiles_with_no_agreement, existing_tid_list_file):
    if not existing_tid_list_file:
        return
    no_agreement_file = str(Path(existing_tid_list_file).parent / "no_agreement_tid_list.txt")
    try:
        with open(no_agreement_file, "w") as f:
            f.write("\n".join(tiles_with_no_agreement) + "\n")
    except Exception as e:
        print(f"Error saving no_agreement_tid_list.txt: {e}")

# ------------- Serial Processing -------------
def _serial(rr_matcher_fpath, preprocessors, map_generator, map_generator_params, ed_rec_rules, ref_rec_rule=None, ref_column_name='CCI_location', ed_column_name='Existing_data_location', stat_dir=None, only_tiles=None, **kws):
    """MOLCX creation based on the existing datasets. Serial processing, no parallelism. Original one

    Args:
        rr_matcher_fpath (str): csv file path to the tile matching result
        ed_rec_rule (str): reclassification rule file path which converts the legend of existing data to MOLCA legend
        ed_rec_rules (str): reclassification rule file folder path which converts the legends of reference data to MOLCA legend
        map_generator (function): a function to generate the required map. the signature of this function is `map_generator(tile_id, list_of_EDnamesper_tile, **kwgs)`. It returns (1) `ok` which indicates if there is agreement (2) a list of map name which are generated in the process and the final element in this list means the final map
        map_generator_params (dict): extra parameters dict for map_generator
        ref_column_name (str, optional): column name of the reference data in the macher file. Defaults to 'CCI_location'.
        ed_column_name (str, optional): column name of the reference data in the matcher file. Defaults to 'Existing_data_location'.
        stat_dir (str, optional): path to save the static information. None means that the error matrix generation will skip. Defaults to None.
        only_tiles (int|string|list|None): tiles that required to handle. None means no restriction, that is, handle every tile; if a number is given, it indicates the number of tiles to be handled; if a string is given, it means only the tile id this parameter indicates will be handled; if a list is given, it means only the tile ids included in this parameter will be handle.
    """
    if stat_dir is not None:
        make_sure_dir_exist(stat_dir)
    datasets_all=pd.read_csv(rr_matcher_fpath)
    ref_unique_values=datasets_all[ref_column_name].unique()
    ignore_eds = kws.get('ignore_eds', [])
    tif_name_type = kws.get('tif_name_type')
    skip_existing = kws.get('skip_existing', False) # whether to skip existing MOLCOPA outputs
    existing_tid_list_file = kws.get('existing_tid_list_file', False)
    existing_tid_list = []
    if existing_tid_list_file and os.path.exists(existing_tid_list_file):
        with open(existing_tid_list_file) as f:
            tmp_list = f.readlines()
            existing_tid_list = [ele.strip() for ele in tmp_list]

    # storing the tiels without agreement
    tiles_with_no_agreement = load_no_agreement_tiles(existing_tid_list_file)
    used_datasets_unique = set()
    used_datasets = []
    #  Traverse the tiles sequentially
    for idx, ref_unique in np.ndenumerate(ref_unique_values):
        #extract only tif file name
        ref_tif_name=Path(ref_unique).stem
        parts=parse_cci_tif_name(ref_unique, tif_name_type)
        region, tile_id, year_satel = parts.region, parts.tile_id, parts.year_satel
        if stat_dir is not None and os.path.exists(f"{stat_dir}{tile_id}.csv"):
            continue
        
        # PreCheck
        if ignore_this_tid(tile_id, existing_tid_list, skip_existing):
            print(f"{Fore.YELLOW}[tid={tile_id}] All MOLCX output files exist and skip_existing={skip_existing}, skip MOLCX generation.{Style.RESET_ALL}")
            continue
        if only_tiles is not None:
            if isinstance(only_tiles, int) and idx[0]>=only_tiles:
                print(f"Break because now we are going to handle #{idx[0]} tile, but only #{only_tiles} tiles are required to handle.")
                break
            elif isinstance(only_tiles, str) and tile_id != only_tiles:
                continue
            elif isinstance(only_tiles, list) and tile_id not in only_tiles:
                continue
    
        # import reference tif
        run_command('r.import', input=ref_unique, output=ref_tif_name, overwrite=True)
        
        # Step: Data Harmonization for reference datasets
        ed_per_tile=datasets_all.loc[datasets_all[ref_column_name]==ref_unique]
        #print(f"[DEBUG] columsn: {ed_per_tile.columns}; ed_column_name = {ed_column_name}")
        ed_per_tile=ed_per_tile[[ed_column_name, 'layer']]
        ed_unique_values=ed_per_tile['layer'].unique()
        # Traverse the EDs sequentially
        for ed_unique in ed_unique_values:
            print(Fore.GREEN + f"Handle Existing Product {ed_unique}" + Style.RESET_ALL)
            ed_name = "_".join(ed_unique.split('_')[:-1])
            # check if ignore this ed
            if ignore_this_ed(ed_unique, ignore_eds):
                print(Fore.RED + f"Ignore Existing Product {ed_unique} because {ignore_eds} is set" + Style.RESET_ALL)
                continue
            
            ed_tiles=ed_per_tile.loc[ed_per_tile['layer']==ed_unique][ed_column_name].to_list()
            rec_rule_path = os.path.join(ed_rec_rules, f"{ed_unique}.txt")
            if not os.path.exists(rec_rule_path):
                rec_rule_path = os.path.join(ed_rec_rules, f"{ed_name}.txt")
            
            prefix = f"{region}_{year_satel}_{ed_unique}_{tile_id}"
            global_params = {
                'region': ref_tif_name,
                'year': int(year_satel),
                'prefix': prefix,
                'outp': f"{prefix}_M", 
                'rule_path': rec_rule_path, 
                'rec_outp': f"{prefix}_M_R"
            }
            prep_steps = preprocessors.get(ed_name, preprocessors['default'])
            preprocess_dataset(ed_tiles, prep_steps, global_params)

        print(Fore.GREEN + "Now we are ready to generate a MOLCX map" + Style.RESET_ALL)
        # set current region to the reference tile
        run_command("g.region", raster=ref_tif_name)
        pattern=region+"*"+tile_id+"_M_R"
        EDs_per_tile=list(parse_command("g.list", type="raster", pattern=pattern).keys())
        # remove the ignore one
        EDs_per_tile = [ele for ele in EDs_per_tile if not ignore_this_ed(ele, ignore_eds)]
        print(f"We have following datasets (total={len(EDs_per_tile)}) for tid={tile_id}: ", EDs_per_tile)
        
        # by now, all data have been pre-processed to reclassified to MOLCX legend.
        # let's generate MOLCX!
        ok, map_names, used_eds = map_generator(
                tile_id, 
                EDs_per_tile,
                ref_tif_name,
                **map_generator_params
            )
        if not ok:
            tiles_with_no_agreement.append(tile_id)
            save_no_agreement_tiles(tiles_with_no_agreement, existing_tid_list_file)
        existing_tid_list.append(tile_id)    
       
        if stat_dir is not None:
            # validation
            rec_ref_name = "R_"+ref_tif_name+"_to_CP"
            if ref_rec_rule:
                # Step: Data Harmonization for reference dataset
                simple_data_harmonization(ref_unique, ref_tif_name, rec_ref_name, ref_rec_rule)
                error_matrix(
                    (rec_ref_name, map_names[-1]),
                    os.path.join(stat_dir, "EMs"),
                    tile_id
                )
            # record existing datasets used, aka, ref_ds_unique_values
            used_datasets_unique.update(ed_unique_values)
            ud = {ele: 1 for ele in ed_unique_values}
            ud['meta'] = used_eds
            ud['tile_id'] = tile_id
            for ele in ed_unique_values:
                for ele2 in used_eds:
                    if ele in ele2:
                        ud[ele] = used_eds[ele2]
                        break
            
            used_datasets.append(ud)

        if existing_tid_list_file:
            with open(existing_tid_list_file, "w") as f:
                f.write("\n".join(existing_tid_list))

    save_used_datasets(used_datasets, stat_dir)
    if existing_tid_list_file:
        with open(existing_tid_list_file, "w") as f:
            f.write("\n".join(existing_tid_list))
        
    save_no_agreement_tiles(tiles_with_no_agreement, existing_tid_list_file)
    return tiles_with_no_agreement

# ------------- Serial Processing Tiles, Parallel Processing EDs -------------
def _parallel_datasets_per_tile(rr_matcher_fpath, preprocessors, map_generator, map_generator_params, ed_rec_rules, ref_rec_rule=None, ref_column_name='CCI_location', ed_column_name='Existing_data_location', stat_dir=None, only_tiles=None, **kws):
    """MOLCX creation based on the existing datasets. Traverse the tiles sequentially and process datasets in parallel for each tile.

    Args:
        rr_matcher_fpath (str): csv file path to the tile matching result
        ed_rec_rule (str): reclassification rule file path which converts the legend of existing data to MOLCA legend
        ed_rec_rules (str): reclassification rule file folder path which converts the legends of reference data to MOLCA legend
        map_generator (function): a function to generate the required map. the signature of this function is `map_generator(tile_id, list_of_EDnamesper_tile, **kwgs)`. It returns (1) `ok` which indicates if there is agreement (2) a list of map name which are generated in the process and the final element in this list means the final map
        map_generator_params (dict): extra parameters dict for map_generator
        ref_column_name (str, optional): column name of the reference data in the macher file. Defaults to 'CCI_location'.
        ed_column_name (str, optional): column name of the reference data in the matcher file. Defaults to 'Existing_data_location'.
        stat_dir (str, optional): path to save the static information. None means that the error matrix generation will skip. Defaults to None.
        only_tiles (int|string|list|None): tiles that required to handle. None means no restriction, that is, handle every tile; if a number is given, it indicates the number of tiles to be handled; if a string is given, it means only the tile id this parameter indicates will be handled; if a list is given, it means only the tile ids included in this parameter will be handle.
    """
    if stat_dir is not None:
        make_sure_dir_exist(stat_dir)
    datasets_all=pd.read_csv(rr_matcher_fpath)
    ref_unique_values=datasets_all[ref_column_name].unique()
    ignore_eds = kws.get('ignore_eds', [])
    tif_name_type = kws.get('tif_name_type')
    skip_existing = kws.get('skip_existing', False) # whether to skip existing MOLCOPA outputs
    existing_tid_list_file = kws.get('existing_tid_list_file', False)
    existing_tid_list = []
    if existing_tid_list_file and os.path.exists(existing_tid_list_file):
        with open(existing_tid_list_file) as f:
            tmp_list = f.readlines()
            existing_tid_list = [ele.strip() for ele in tmp_list]

    # storing the tiels without agreement
    tiles_with_no_agreement = load_no_agreement_tiles(existing_tid_list_file)
    used_datasets_unique = set()
    used_datasets = []
    #  Traverse the tiles sequentially
    for idx, ref_unique in np.ndenumerate(ref_unique_values):
        #extract only tif file name
        ref_tif_name=Path(ref_unique).stem
        #split name and get the meaning of peaces
        parts=parse_cci_tif_name(ref_unique, tif_name_type)
        region, tile_id, year_satel = parts.region, parts.tile_id, parts.year_satel
        if stat_dir is not None and os.path.exists(f"{stat_dir}{tile_id}.csv"):
            continue
        
        # PreCheck
        if ignore_this_tid(tile_id, existing_tid_list, skip_existing):
            print(f"{Fore.YELLOW}[tid={tile_id}] All MOLCX output files exist and skip_existing={skip_existing}, skip MOLCX generation.{Style.RESET_ALL}")
            continue
        if only_tiles is not None:
            if isinstance(only_tiles, int) and idx[0]>=only_tiles:
                print(f"Break because now we are going to handle #{idx[0]} tile, but only #{only_tiles} tiles are required to handle.")
                break
            elif isinstance(only_tiles, str) and tile_id != only_tiles:
                continue
            elif isinstance(only_tiles, list) and tile_id not in only_tiles:
                continue
    
        # import reference tif
        run_command('r.import', input=ref_unique, output=ref_tif_name, overwrite=True)
        
        # Step: Data Harmonization for reference datasets
        ed_per_tile=datasets_all.loc[datasets_all[ref_column_name]==ref_unique]
        #print(f"[DEBUG] columsn: {ed_per_tile.columns}; ed_column_name = {ed_column_name}")
        ed_per_tile=ed_per_tile[[ed_column_name, 'layer']]
        ed_unique_values=ed_per_tile['layer'].unique()
        # Parallel Computing in ED level!
        num_workers = min(consts.NUM_WORKERS, cpu_count())
        with ProcessPoolExecutor(max_workers=num_workers) as pool:
            futures = []
            for ed_unique in ed_unique_values:
                print(Fore.GREEN + f"Handle Existing Product {ed_unique}" + Style.RESET_ALL)
                # check if ignore this ed
                if ignore_this_ed(ed_unique, ignore_eds):
                    print(Fore.RED + f"Ignore Existing Product {ed_unique} because {ignore_eds} is set" + Style.RESET_ALL)
                    continue
                ed_name = "_".join(ed_unique.split('_')[:-1])
                ed_tiles=ed_per_tile.loc[ed_per_tile['layer']==ed_unique][ed_column_name].to_list()
                rec_rule_path = os.path.join(ed_rec_rules, f"{ed_unique}.txt")
                if not os.path.exists(rec_rule_path):
                    rec_rule_path = os.path.join(ed_rec_rules, f"{ed_name}.txt")
                
                prefix = f"{region}_{year_satel}_{ed_unique}_{tile_id}"
                global_params = {
                    'region': ref_tif_name,
                    'year': int(year_satel),
                    'prefix': prefix,
                    'outp': f"{prefix}_M", 
                    'rule_path': rec_rule_path, 
                    'rec_outp': f"{prefix}_M_R"
                }
                prep_steps = preprocessors.get(ed_name, preprocessors['default'])
                #preprocess_dataset(ed_tiles, prep_steps, global_params)
                future = pool.submit(preprocess_dataset_with_temp_region, ed_tiles, prep_steps, global_params)
                futures.append(future)
            # wait all the processes completed
            for future in concurrent.futures.as_completed(futures):
                result = future.result()

        print(Fore.GREEN + "Now we are ready to generate a MOLCX map" + Style.RESET_ALL)
        # set current region to the reference tile
        run_command("g.region", raster=ref_tif_name)
        pattern=region+"*"+tile_id+"_M_R"
        EDs_per_tile=list(parse_command("g.list", type="raster", pattern=pattern).keys())
        # remove the ignore one
        EDs_per_tile = [ele for ele in EDs_per_tile if not ignore_this_ed(ele, ignore_eds)]
        print(f"We have following datasets (total={len(EDs_per_tile)}) for tid={tile_id}: ", EDs_per_tile)
        
        # by now, all data have been pre-processed to reclassified to MOLCX legend.
        # let's generate MOLCX!
        ok, map_names,used_eds = map_generator(
                tile_id, 
                EDs_per_tile,
                ref_tif_name,
                **map_generator_params
            )
        if not ok:
            tiles_with_no_agreement.append(tile_id)
            save_no_agreement_tiles(tiles_with_no_agreement, existing_tid_list_file)
        existing_tid_list.append(tile_id) 
       
        if stat_dir is not None:
            # validation
            rec_ref_name = "R_"+ref_tif_name+"_to_CP"
            if ref_rec_rule:
                # Step: Data Harmonization for reference dataset
                simple_data_harmonization(ref_unique, ref_tif_name, rec_ref_name, ref_rec_rule)
                error_matrix(
                    (rec_ref_name, map_names[-1]),
                    os.path.join(stat_dir, "EMs"),
                    tile_id
                )
            # record existing datasets used, aka, ref_ds_unique_values
            used_datasets_unique.update(ed_unique_values)
            ud = {ele: 1 for ele in ed_unique_values}
            ud['meta'] = used_eds
            ud['tile_id'] = tile_id
            for ele in ed_unique_values:
                for ele2 in used_eds:
                    if ele in ele2:
                        ud[ele] = used_eds[ele2]
                        break
            used_datasets.append(ud)
            
        if existing_tid_list_file:
            with open(existing_tid_list_file, "w") as f:
                f.write("\n".join(existing_tid_list))

    save_used_datasets(used_datasets, stat_dir)
    if existing_tid_list_file:
        with open(existing_tid_list_file, "w") as f:
            f.write("\n".join(existing_tid_list))
        
    return tiles_with_no_agreement

# ------------- Parallel Processing Tiles, Serial Processing EDs (WGS84)-------------
def _process_tile(tile, ed_per_tile, preprocessors, map_generator, map_generator_params, ed_rec_rules, ref_rec_rule, ed_column_name, stat_dir, only_tiles, **kws):
    #extract only tif file name
    ref_tif_name=Path(tile).stem
    tif_name_type = kws.get('tif_name_type')
    #split name and get the meaning of peaces
    parts=parse_cci_tif_name(ref_tif_name, tif_name_type)
    region, tile_id, year_satel = parts.region, parts.tile_id, parts.year_satel
    if stat_dir is not None and os.path.exists(os.path.join(stat_dir, f"{tile_id}.csv")):
        print(f'{Fore.YELLOW}Skip {tile_id} because it has been already processed.{Style.RESET_ALL}')
        return False, tile_id, {}
    
    if only_tiles is not None:
        if isinstance(only_tiles, str) and tile_id != only_tiles:
            return False, tile_id, {}
        elif isinstance(only_tiles, list) and tile_id not in only_tiles:
            return False, tile_id, {}

    ignore_eds = kws.get('ignore_eds', [])
    with grass_temp_region():  # 每个进程使用独立 region
        # import reference tif
        run_command('r.import', input=tile, output=ref_tif_name, overwrite=True)
        # get all used existing datasets
        ed_unique_values=ed_per_tile['layer'].unique()
        #NOTE Keep this part serially!!!
        for ed_unique in ed_unique_values:
            print(Fore.GREEN + f"Handle Existing Product {ed_unique}" + Style.RESET_ALL)
            # check if ignore this ed
            if ignore_this_ed(ed_unique, ignore_eds):
                print(Fore.RED + f"Ignore Existing Product {ed_unique} because {ignore_eds} is set" + Style.RESET_ALL)
                continue
            ed_name = "_".join(ed_unique.split('_')[:-1])
            ed_tiles=ed_per_tile.loc[ed_per_tile['layer']==ed_unique][ed_column_name].to_list()
            rec_rule_path = os.path.join(ed_rec_rules, f"{ed_unique}.txt")
            if not os.path.exists(rec_rule_path):
                #print(f'[DEBUG]REC Rule {rec_rule_path} does not exist, use {ed_name}.txt!')
                rec_rule_path = os.path.join(ed_rec_rules, f"{ed_name}.txt")
            
            prefix = f"{region}_{year_satel}_{ed_unique}_{tile_id}"
            global_params = {
                'region': ref_tif_name,
                'year': int(year_satel),
                'prefix': prefix,
                'outp': f"{prefix}_M", 
                'rule_path': rec_rule_path, 
                'rec_outp': f"{prefix}_M_R"
            }
            prep_steps = preprocessors.get(ed_name, preprocessors['default'])
            preprocess_dataset(ed_tiles, prep_steps, global_params)

        print(Fore.GREEN + "Now we are ready to generate a MOLCX map" + Style.RESET_ALL)
        # set current region to the reference tile
        run_command("g.region", raster=ref_tif_name)
        pattern=region+"*"+tile_id+"_M_R"
        EDs_per_tile=list(parse_command("g.list", type="raster", pattern=pattern).keys())
        # remove the ignore one
        EDs_per_tile = [ele for ele in EDs_per_tile if not ignore_this_ed(ele, ignore_eds)]
        print(f"We have following datasets (total={len(EDs_per_tile)}) for tid={tile_id}: ", EDs_per_tile)
        
        # by now, all data have been pre-processed to reclassified to MOLCX legend.
        # let's generate MOLCX!
        ok, map_names, used_eds = map_generator(
                tile_id, 
                EDs_per_tile,
                ref_tif_name,
                **map_generator_params
            )   
    
        ud = {}
        if stat_dir is not None:
            # validation
            rec_ref_name = "R_"+ref_tif_name+"_to_CP"
            if ref_rec_rule:
                # Step: Data Harmonization for reference dataset
                simple_data_harmonization(tile, ref_tif_name, rec_ref_name, ref_rec_rule)
                error_matrix(
                    (rec_ref_name, map_names[-1]),
                    os.path.join(stat_dir, "EMs"),
                    tile_id
                )
            # record existing datasets used, aka, ref_ds_unique_values
            ud = {ele: 0 for ele in ed_unique_values}
            for ele in ed_unique_values:
                for ele2 in used_eds:
                    if ele in ele2:
                        ud[ele] = used_eds[ele2]
                        break
            ud['meta'] = used_eds
            ud['tile_id'] = tile_id
            print(f"used_eds: {used_eds}\nud:{ud}")
            
    return ok, tile_id, ud
     
def _parallel_tiles(rr_matcher_fpath, preprocessors, map_generator, map_generator_params, ed_rec_rules, ref_rec_rule=None, ref_column_name='CCI_location', ed_column_name='Existing_data_location', stat_dir=None, only_tiles=None, **kws):
    """MOLCX creation based on the existing datasets. Tiles are processed in parallel, and each tile processes datasets sequentially.
    Default method for WGS84 data.

    Args:
        rr_matcher_fpath (str): csv file path to the tile matching result
        ed_rec_rule (str): reclassification rule file path which converts the legend of existing data to MOLCA legend
        ed_rec_rules (str): reclassification rule file folder path which converts the legends of reference data to MOLCA legend
        map_generator (function): a function to generate the required map. the signature of this function is `map_generator(tile_id, list_of_EDnamesper_tile, **kwgs)`. It returns (1) `ok` which indicates if there is agreement (2) a list of map name which are generated in the process and the final element in this list means the final map
        map_generator_params (dict): extra parameters dict for map_generator
        ref_column_name (str, optional): column name of the reference data in the macher file. Defaults to 'CCI_location'.
        ed_column_name (str, optional): column name of the reference data in the matcher file. Defaults to 'Existing_data_location'.
        stat_dir (str, optional): path to save the static information. None means that the error matrix generation will skip. Defaults to None.
        only_tiles (int|string|list|None): tiles that required to handle. None means no restriction, that is, handle every tile; if a number is given, it indicates the number of tiles to be handled; if a string is given, it means only the tile id this parameter indicates will be handled; if a list is given, it means only the tile ids included in this parameter will be handle.
    """
    if stat_dir is not None:
        make_sure_dir_exist(stat_dir)
    datasets_all=pd.read_csv(rr_matcher_fpath)
    ref_unique_values=datasets_all[ref_column_name].unique()
    skip_existing = kws.get('skip_existing', False) # whether to skip existing MOLCOPA outputs
    existing_tid_list_file = kws.get('existing_tid_list_file', False)
    existing_tid_list = []
    if existing_tid_list_file and os.path.exists(existing_tid_list_file):
        with open(existing_tid_list_file) as f:
            tmp_list = f.readlines()
            existing_tid_list = [ele.strip() for ele in tmp_list]

    # storing the tiels without agreement
    tiles_with_no_agreement = load_no_agreement_tiles(existing_tid_list_file)
    used_datasets = []

    # Parallel Computing in Tile level!
    num_workers = min(consts.NUM_WORKERS, cpu_count())
    with ProcessPoolExecutor(max_workers=num_workers) as pool:
        futures = []
        for idx, ref_unique in np.ndenumerate(ref_unique_values):
            print(f"Handle #{idx} tile")
            #PRECHECK
            if ignore_this_tid(tile_id, existing_tid_list, skip_existing):
                print(f"{Fore.YELLOW}[tid={tile_id}] All MOLCX output files exist and skip_existing={skip_existing}, skip MOLCX generation.{Style.RESET_ALL}")
                continue
            if isinstance(only_tiles, int) and idx[0]>=only_tiles:
                print(f"Break because now we are going to handle #{idx[0]} tile, but only #{only_tiles} tiles are required to handle.")
                continue
            # collect params
            ed_per_tile=datasets_all.loc[datasets_all[ref_column_name]==ref_unique][[ed_column_name, 'layer']].copy()
            
            futures.append(pool.submit(_process_tile, ref_unique, ed_per_tile, preprocessors, map_generator, map_generator_params, ed_rec_rules, ref_rec_rule, ed_column_name, stat_dir, only_tiles, **kws))

        # populate tiles_with_no_agreement, used_datasets_unique and used_datasets based on the results
        for future in as_completed(futures):
            ok, tile_id, ud = future.result()
            if not ok:
                tiles_with_no_agreement.append(tile_id)
                save_no_agreement_tiles(tiles_with_no_agreement, existing_tid_list_file)
            existing_tid_list.append(tile_id)
            if ud: used_datasets.append(ud)
            if existing_tid_list_file:
                with open(existing_tid_list_file, "w") as f:
                    f.write("\n".join(existing_tid_list))


    save_used_datasets(used_datasets, stat_dir)
    if existing_tid_list_file:
        with open(existing_tid_list_file, "w") as f:
            f.write("\n".join(existing_tid_list))
        
    return tiles_with_no_agreement


# ------------- Parallel Processing Tiles, Serial Processing EDs (UTM)-------------
def _process_tile_utm(tile_info, preprocessors, map_generator, map_generator_params, ed_rec_rules, ref_rec_rule, ed_column_name, stat_dir, only_tiles, **kws):
    """Process a single tile in UTM coordinate system.
    tile_info: a dictionary containing all the meta information of the tile, including: 
       - tile_id: the tile id
       - tile_crs: the crs of the tile
       - tile_geom_utm: the geometry of the tile in utm coordinate system
       - ed_data: a DataFrame containing the existing datasets information for this tile, with columns:
            - ed_column_name: the location of the existing dataset
            - layer: the layer name of the existing dataset
    """
    tile_id = tile_info['tile_id']
    tile_crs = tile_info['tile_crs']
    tile_geom = tile_info['tile_geom_utm']
    tile_res = tile_info.get('tile_resolution', consts.DEFAULT_RESOLUTION)
    ed_per_tile = tile_info['ed_data']
    if stat_dir is not None and os.path.exists(os.path.join(stat_dir, f"{tile_id}.csv")):
        print(f'{Fore.YELLOW}Skip {tile_id} because it has been already processed.{Style.RESET_ALL}')
        return False, tile_id, {}
    
    region, year = kws.get('region'), kws.get('year')
    ignore_eds = kws.get('ignore_eds', [])
    
    # PreCheck
    if only_tiles is not None:
        if isinstance(only_tiles, str) and tile_id != only_tiles:
            print(f"Skip tile {tile_id} because only tile {only_tiles} is required to handle.")
            return False, tile_id, {}
        elif isinstance(only_tiles, list) and tile_id not in only_tiles:
            print(f"Skip tile {tile_id} because only tiles {only_tiles} are required to handle.")
            return False, tile_id, {}

    # ATTENTION: cleanup parameter should be set dynamically based on the situation in the future!!!
    with grass_dynamic_location(tile_id, tile_crs, cleanup=True):  # create a dynamic location for each tile
        tmp_tile_geojson_path = None
        try:
            # === define region based on the tile geometry ===
            tile_vect_name = f"tile_{tile_id}_boundary"
            tile_vect_geojson_data = {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"id": 1},
                        "geometry": shapely.geometry.mapping(tile_geom)
                    }
                ]
            }
            with tempfile.NamedTemporaryFile(mode='w', suffix='.geojson', delete=False) as tmp_file:
                json.dump(tile_vect_geojson_data, tmp_file)
                tmp_tile_geojson_path = tmp_file.name

            # import the tile boundary vector
            # input: temporary file path
            run_command('v.in.ogr', input=tmp_tile_geojson_path, output=tile_vect_name, overwrite=True, flags='o')
            # set region based on the tile vector
            geom_info = parse_command('v.info', map=tile_vect_name, flags='g')
            raw_n, raw_s, raw_e, raw_w = float(geom_info['north']), float(geom_info['south']), float(geom_info['east']), float(geom_info['west'])
            ## Smart Snapping
            def snap_to_grid(val, grid_size=tile_res):
                return round(val / grid_size) * grid_size
            snapped_n, snapped_s, snapped_e, snapped_w = snap_to_grid(raw_n), snap_to_grid(raw_s), snap_to_grid(raw_e), snap_to_grid(raw_w)
            print(f"[{tile_id}] Setting region to Tile Geometry with {tile_res}m resolution ({raw_n}->{snapped_n} | {raw_s}->{snapped_s} | {raw_e}->{snapped_e} | {raw_w}->{snapped_w})...")
            # res: 2D grid resolution (north-south and east-west)
            # -a Align region to resolution (default = align to bounds, works only for 2D resolution)
            region_params = {
                "n": snapped_n, "s": snapped_s, "e": snapped_e, "w": snapped_w,
                "res": tile_res,
                "flags": "a"
            }
            run_command("g.region", **region_params)
            # === Handle ED data ===
            # get all used existing datasets
            ed_unique_values=ed_per_tile['layer'].unique()
            #NOTE Keep this part serially!!!
            for ed_unique in ed_unique_values:
                print(Fore.GREEN + f"Handle Existing Product {ed_unique}" + Style.RESET_ALL)
                # check if ignore this ed
                if ignore_this_ed(ed_unique, ignore_eds):
                    print(Fore.RED + f"Ignore Existing Product {ed_unique} because {ignore_eds} is set" + Style.RESET_ALL)
                    continue
                ed_name = "_".join(ed_unique.split('_')[:-1])
                ed_tiles=ed_per_tile.loc[ed_per_tile['layer']==ed_unique][ed_column_name].to_list()
                rec_rule_path = os.path.join(ed_rec_rules, f"{ed_unique}.txt")
                if not os.path.exists(rec_rule_path):
                    #print(f'[DEBUG]REC Rule {rec_rule_path} does not exist, use {ed_name}.txt!')
                    rec_rule_path = os.path.join(ed_rec_rules, f"{ed_name}.txt")
                
                prefix = f"{region}_{year}_{ed_unique}_{tile_id}"
                global_params = {
                    'region': region_params,
                    'year': int(year),
                    'prefix': prefix,
                    'outp': f"{prefix}_M", 
                    'rule_path': rec_rule_path, 
                    'rec_outp': f"{prefix}_M_R"
                }
                
                print(f"[DEBUG] preprocessors keys: {list(preprocessors.keys())}, can we find {ed_name}? {ed_name in preprocessors.keys()}")
                prep_steps = preprocessors.get(ed_name, preprocessors['default'])
                print(f"[DEBUG] Preprocessing {ed_name} with params: {prep_steps}")
                preprocess_dataset(ed_tiles, prep_steps, global_params)

            print(Fore.GREEN + "Now we are ready to generate a MOLCX map" + Style.RESET_ALL)
            # set current region to the reference tile
            run_command("g.region", **region_params)
            pattern=region+"*"+tile_id+"_M_R"
            EDs_per_tile=list(parse_command("g.list", type="raster", pattern=pattern).keys())
            # remove the ignore one
            EDs_per_tile = [ele for ele in EDs_per_tile if not ignore_this_ed(ele, ignore_eds)]
            print(f"We have following datasets (total={len(EDs_per_tile)}) for tid={tile_id}: ", EDs_per_tile)
            
            # by now, all data have been pre-processed to reclassified to MOLCX legend.
            # let's generate MOLCX!
            ok, map_names, used_eds = map_generator(
                    tile_id, 
                    EDs_per_tile,
                    region=region_params,
                    **map_generator_params
                )   
        
            ud = {}
            if stat_dir is not None:
                # record existing datasets used, aka, ref_ds_unique_values
                ud = {ele: 0 for ele in ed_unique_values}
                for ele in ed_unique_values:
                    for ele2 in used_eds:
                        if ele in ele2:
                            ud[ele] = used_eds[ele2]
                            break
                ud['meta'] = used_eds
                ud['tile_id'] = tile_id
                print(f"used_eds: {used_eds}\nud:{ud}")
        finally:
            # clean up temporary files
            if tmp_tile_geojson_path and os.path.exists(tmp_tile_geojson_path):
                try:
                    os.remove(tmp_tile_geojson_path)
                except OSError:
                    pass

    return ok, tile_id, ud
     
     
def _parallel_tiles_utm(rr_matcher_fpath, preprocessors, map_generator, map_generator_params, ed_rec_rules, ref_rec_rule=None, ref_column_name='Tile_ID', ed_column_name='Existing_data_location', stat_dir=None, only_tiles=None, **kws):
    """MOLCX creation based on the existing datasets. Tiles are processed in parallel, and each tile processes datasets sequentially.
    For UTM data.
    Args:
        rr_matcher_fpath (str): gpkg file path to the tile matching result
        ed_rec_rule (str): reclassification rule file path which converts the legend of existing data to MOLCA legend
        ed_rec_rules (str): reclassification rule file folder path which converts the legends of reference data to MOLCA legend
        map_generator (function): a function to generate the required map. the signature of this function is `map_generator(tile_id, list_of_EDnamesper_tile, **kwgs)`. It returns (1) `ok` which indicates if there is agreement (2) a list of map name which are generated in the process and the final element in this list means the final map
        map_generator_params (dict): extra parameters dict for map_generator  
        ref_column_name (str, optional): column name of the reference TID data in the macher file. Defaults to 'Tile_ID'.
        ed_column_name (str, optional): column name of the reference data in the matcher file. Defaults to 'Existing_data_location'.
        stat_dir (str, optional): path to save the static information. None means that the error matrix generation will skip. Defaults to None.
        only_tiles (int|string|list|None): tiles that required to handle. None means no restriction, that is, handle every tile; if a number is given, it indicates the number of tiles to be handled; if a string is given, it means only the tile id this parameter indicates will be handled; if a list is given, it means only the tile ids included in this parameter will be handle.
    """
    if stat_dir is not None: make_sure_dir_exist(stat_dir)
    # read GeoPackage file
    gdf=gpd.read_file(rr_matcher_fpath)
    # make sure the geometry valid
    gdf = gdf[gdf.geometry.notnull()]
    # extract unique tile ids
    unique_tile_ids=gdf[ref_column_name].unique()
    skip_existing = kws.get('skip_existing', False) # whether to skip existing MOLCOPA outputs
    existing_tid_list_file = kws.get('existing_tid_list_file', False)
    existing_tid_list = []
    if existing_tid_list_file and os.path.exists(existing_tid_list_file):
        with open(existing_tid_list_file) as f:
            tmp_list = f.readlines()
            existing_tid_list = [ele.strip() for ele in tmp_list]

    # storing the tiels without agreement
    tiles_with_no_agreement = load_no_agreement_tiles(existing_tid_list_file)
    used_datasets = []

    # optional cheap check on exported outputs (e.g. MOLCOPA tiffs), so finished tiles that are missing
    # from existing_tid_list (e.g. after a crash) are not re-preprocessed
    output_exists_fn = kws.get('output_exists_fn', None)

    # Parallel Computing in Tile level!
    num_workers = min(consts.NUM_WORKERS, cpu_count())
    with ProcessPoolExecutor(max_workers=num_workers) as pool:
        futures = {}
        for idx, tile_id in np.ndenumerate(unique_tile_ids):
            print(f"Scheduling #{idx} tile: {tile_id}")
            #PRECHECK
            if ignore_this_tid(tile_id, existing_tid_list, skip_existing):
                print(f"{Fore.YELLOW}[tid={tile_id}] All MOLCX output files exist and skip_existing={skip_existing}, skip MOLCX generation.{Style.RESET_ALL}")
                continue
            if skip_existing and output_exists_fn is not None and output_exists_fn(tile_id):
                print(f"{Fore.YELLOW}[tid={tile_id}] Output files already exist on disk but tile is not in existing_tid_list, record it and skip.{Style.RESET_ALL}")
                existing_tid_list.append(tile_id)
                continue
            if isinstance(only_tiles, int) and idx[0]>=only_tiles:
                print(f"Break because now we are going to handle #{idx[0]} tile, but only #{only_tiles} tiles are required to handle.")
                continue
            # extract all rows for this tile_id
            tile_rows=gdf.loc[gdf[ref_column_name]==tile_id]
            # get meta data
            first_row=tile_rows.iloc[0]
            tile_crs=first_row['tile_crs'] if 'tile_crs' in first_row else get_epsg_from_tileid(tile_id)
            tile_crs_code = int(tile_crs.split(':')[-1]) if isinstance(tile_crs, str) else tile_crs
            tile_geom=first_row['geometry']
            # reproject to specific UTM crs
            tile_geom_utm=gpd.GeoSeries([tile_geom], crs=gdf.crs).to_crs(epsg=tile_crs_code).iloc[0]
            tile_res = first_row['tile_resolution']
            tile_info = {
                'tile_id': tile_id,
                'tile_crs': tile_crs,
                'tile_geom_utm': tile_geom_utm,
                'ed_data': tile_rows[[ed_column_name, 'layer']].copy(),
                'tile_resolution': tile_res,
            }
            
            fut = pool.submit(_process_tile_utm, tile_info, preprocessors, map_generator, map_generator_params, ed_rec_rules, ref_rec_rule, ed_column_name, stat_dir, only_tiles, **kws)
            futures[fut] = tile_id

        # populate tiles_with_no_agreement, used_datasets_unique and used_datasets based on the results
        for future in as_completed(futures):
            try:
                ok, tile_id, ud = future.result()
            except Exception as e:
                # one failing tile must not stop recording the others; it is not added to existing_tid_list, so it is retried next run
                print(f"{Fore.RED}[tid={futures[future]}] FAILED: {type(e).__name__}: {e}{Style.RESET_ALL}")
                if stat_dir is not None:
                    with open(os.path.join(stat_dir, "failed_tiles.txt"), "a") as f:
                        f.write(f"{futures[future]}\t{type(e).__name__}: {e}\n")
                continue
            if not ok:
                tiles_with_no_agreement.append(tile_id)
                save_no_agreement_tiles(tiles_with_no_agreement, existing_tid_list_file)
            existing_tid_list.append(tile_id)
            if ud: used_datasets.append(ud)
            if existing_tid_list_file:
                with open(existing_tid_list_file, "w") as f:
                    f.write("\n".join(existing_tid_list))


    save_used_datasets(used_datasets, stat_dir)
    if existing_tid_list_file:
        with open(existing_tid_list_file, "w") as f:
            f.write("\n".join(existing_tid_list))
            print(f"Existing TID List is saved to {existing_tid_list_file}.")
        
    return tiles_with_no_agreement