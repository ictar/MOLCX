'''
 * @author QiongjieX
 * @email qiongjie.xu@polimi.it
 * @create date 2025-03-20 14:52:11
 * @modify date 2025-03-20 14:52:11
 * @desc Map of Land Cover Occurrence  (MOLCO) generation
'''
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from grass.script import run_command, read_command
import numpy as np 
import pandas as pd
from colorama import Fore, Style
from utils.timing import timing
from molcx.preprocess import *
from molcx.generator import molcx_generator
from config.consts import MOLCA_Label_Codes, DEFAULT_TARGET_NO_DATA, LOG_LEVEL

def get_ds_label_to_val(ds):
    sep = ":"
    categories = read_command("r.category", map=ds, separator=sep).strip().split("\n")
    return {cat.split(sep)[1].strip(): int(cat.split(sep)[0]) for cat in categories}
    
def molco_generation(tid, dss, region, **kws):
    """MOLCO generation

    Args:
        tid (str): tile id
        dss (list): list of dataset name which have the same legend
        region (str or dict): region setting, str means raster name; dict means region parameters
        cp_name (str): name of the cross product
        molco_name (str): name of the MOLCN

    Returns:
        bool: indicate if the MOLCN is generated or not
    """
    target_no_data = kws.get('target_no_data', DEFAULT_TARGET_NO_DATA)
    label_codes = kws.get('label_codes', MOLCA_Label_Codes)
    stat_dir = kws.get('stat_dir', '.')
    output_map_names = []
    # 0. Set region
    # Update in 20260113: support both str and dict for region. Currently, str means raster name; dict means region parameters and it is used for vector region setting
    if isinstance(region, str):
        run_command("g.region", raster=region)
    elif isinstance(region, dict):
        run_command("g.region", **region)
    # 1. define all LC class
    lc_classes = [ele[0] for ele in sorted(label_codes.items(), key=lambda kv: (kv[1], kv[0]))]
    non_lc_classes = [f"Non_{lc}" for lc in lc_classes]
    all_classes = lc_classes + non_lc_classes
    print(f"[DEBUG] all classes: {all_classes}")
    # 2. calculate for each LC class
    ## get label_to_value for each ds for convinience
    dss_label_to_val = {ds: get_ds_label_to_val(ds) for ds in dss}
    for lc in all_classes:
        print(f"[DEBUG] Calucate MOLCO for class {lc} for tile {tid}")
        presence_maps = []
        # TODO parallizing....
        for _, map_name in enumerate(dss):
            # generate binary map for each input and each lc class
            # if value of a pixel in input is NULL, keep NULL;
            # if value of a pixel in input is {lc}, set to 1;
            # else, set to 0
            temp_map = f"{map_name}_{lc}"
            ds_label_to_val = dss_label_to_val[map_name]
            if lc in ds_label_to_val: # this map doe this {lc}
                expression = f'"{temp_map}" = if(isnull({map_name}), null(), if({map_name} == {ds_label_to_val[lc]}, 1, 0))'
            else:
                # this map does not have this {lc}
                # thus, set NULL NULL and all other value to 0
                expression = f'"{temp_map}" = if(isnull({map_name}), null(), 0)'
                
            run_command("r.mapcalc", expression=expression, overwrite=True)
            presence_maps.append(temp_map)
            
        # caculate LC class occurrence
        out_molco = f"MOLCO_{tid}_{lc}"
        run_command("r.series", input=",".join(presence_maps), output=out_molco, method="sum", overwrite=True)
        # set null
        run_command("r.null", map=out_molco, null=target_no_data)        
        output_map_names.append(out_molco)

    # output for debug
    if LOG_LEVEL == 'DEBUG':
        # firstly, create a group
        out_group = f"MOLCO_{tid}_group"
        run_command("i.group", group=out_group, subgroup=out_group, input=",".join(output_map_names))
        # then we can export all bands
        run_command("r.out.gdal", input=out_group, output=os.path.join(stat_dir, f"MOLCO_{tid}.tif"), type="Byte", nodata=target_no_data, overwrite=True, flags='f')
        for ds in dss:
            run_command("r.out.gdal", input=ds, output=os.path.join(stat_dir, f"{ds}.tif"), nodata=target_no_data, overwrite=True, flags='f')
            
    return True, output_map_names


@timing
def MOLCO(rr_matcher_fpath, clsfied_rec_rule, ref_rec_rules, preprocessors, clsfied_column_name='CCI_location', ref_column_name='Existing_data_location', stat_dir=None, only_tiles=None, target_no_data=DEFAULT_TARGET_NO_DATA, **kws):
    """MOLCN creation based on the reference datasets, and calculate the error matrix between the classified data and MOLCN if needed.

    Args:
        rr_matcher_fpath (str): csv file path to the tile matching result
        clsfied_rec_rule (str): reclassification rule file path which converts the legend of classfied data to MOLCN legend
        ref_rec_rules (str): reclassification rule file folder path which converts the legends of reference data to MOLCN legend
        clsfied_column_name (str, optional): column name of the classified data in the macher file. Defaults to 'CCI_location'.
        ref_column_name (str, optional): column name of the reference data in the matcher file. Defaults to 'Existing_data_location'.
        stat_dir (str, optional): path to save the static information, including error matrix file. None means that the error matrix generation will skip. Defaults to None.
    """    
    map_generator_params = {"target_no_data": target_no_data, "stat_dir": stat_dir}
    return molcx_generator(
        rr_matcher_fpath, preprocessors,
        molco_generation, map_generator_params, ref_rec_rules, clsfied_rec_rule,
        clsfied_column_name, ref_column_name, stat_dir, only_tiles, **kws)

