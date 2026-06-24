'''
 * @author QiongjieX
 * @email qiongjie.xu@polimi.it
 * @create date 2024-07-10 14:52:11
 * @modify date 2024-07-10 14:52:11
 * @desc Map of Land Cover Agreement (MOLCA) generation
'''
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
import traceback
from grass.script import run_command, parse_command
import numpy as np 
import pandas as pd

from collections import defaultdict, Counter

from utils.timing import timing
from utils.visualization import vis_raster_class_dist
from utils.path import make_sure_dir_exist
from utils.str_ops import divide_dss_multi_binary
from utils.raster_grass import export_raster_from_grassdb
from molcx.preprocess import *
from molcx.generator import molcx_generator
from config import consts

def molca_generation_v1(tid, dss, region, **kws):
    """Depreciated: MOLCA generation (consistent with phase 1)

    Args:
        tid (str): tile id
        dss (list): list of dataset name which have the same legend
        cp_name (str): name of the cross product
        molca_name (str): name of the MOLCA

    Returns:
        bool: indicate if the MOLCA is generated or not
    """
    print(f"[DEBUG]kws: {kws}")
    label_codes = kws.get('label_codes', consts.MOLCA_Label_Codes)
    stat_dir = kws.get('stat_dir', '.')
    molca_dir = kws.get('molca_dir', None)
    output_map_names = []
    cp_name, molca_name = f"MOLCA_{tid}", f"MOLCA_{tid}_F"
    #0. Set region
    run_command("g.region", raster=region)
    #1. Computation of Cross Product. A cross-product was computed from the non-reference datasets, which generated a raster map with different values representing combinations of class values found within the input layers.
    run_command("r.cross", input=dss, output=cp_name, overwrite=True)
    output_map_names.append(cp_name)

    #2. Identification of agreement combinations. The cross-product labels were analyzed to identify agreement labels, which were defined as labels that appeared consistently across all input HRLCs or at least two HRLCs, with other labels considered null. The agreement labels and their associated values were converted into reclassification rules.
    cp_combinations=pd.DataFrame(parse_command("r.category", map=cp_name,separator="; ").keys())
    cp_combinations=cp_combinations[0].str.split("; ", expand=True)
    dss.insert(0, 'Value')
    col_names=dss
    cp_combinations.columns=col_names
    list_combinations=cp_combinations.set_index('Value')
    print(f"[DEBUG] list_combinations: \n{list_combinations}")
    list_combinations.to_csv(os.path.join(stat_dir, f"tmp_{cp_name}_list_combinations_molca.csv"))
    used_eds = list_combinations.replace(to_replace='NULL', value=pd.NA).count().to_dict()
    # extraction of agreement combinations
    # create an empty list where to store IDs for which all maps show the same class
    lc_classes = [ele[0] for ele in sorted(label_codes.items(), key=lambda kv: (kv[1], kv[0]))]
    non_lc_classes = [f"Non_{lc}" for lc in lc_classes]
    
    suitable_IDs=[]
    # get list of IDs
    row_IDs=list(list_combinations.index.values)
    
    for row_ID in row_IDs:
        list_all=list(list_combinations.loc[row_ID, :])
        # handle XX and Non_XX
        replacements = {ele: 'NULL' for ele in non_lc_classes}
        for non_xx in non_lc_classes:
            xx = non_xx[len("Non_"):]
            if xx in lc_classes:
                if (xx in list_all) & (non_xx in list_all):
                    #print(f"Find pair {xx} and {non_xx}")
                    replacements.pop(non_xx, None)
                    break
                    
        replacements.update({'Water_permanent':'Water','Water_seasonal':'Water',})
        list_all = [replacements.get(x, x) for x in list_all]

        unique_IDs=np.unique(list_all, return_counts=True)
        comb=list(unique_IDs[0]) # unique lc class, including 'NULL'
        if "NULL" in comb: # drop NULL
            comb.remove('NULL')
        count=0
        if len(comb) > 0:
            count=unique_IDs[1][np.where(unique_IDs[0]==comb[0])[0][0]]
        else: print(f"Empty combination: {comb} (unique_IDs: {unique_IDs})")
        comb.append(count)
        comb.append(row_ID)
        # now var `comb` is [lc1, lc2, ..., lcN, num_lc1, row_ID]  
        #print(row_ID, len(comb),comb)
        if ((len(comb)<4) & (count>1)): # only one lc class and more than one map have this class. This means that we can assign this lc class to this pixel. In this case, var `comb` is [lc, num_lc(>1), row_ID]
            print(count)
            print(list_all)
            suitable_IDs.append(comb)
    #print(suitable_IDs)
    
    if len(suitable_IDs)==0:
        print(tid+" has no pixels in agreement")
        return False, [], used_eds
    
    suitable_IDs=pd.DataFrame(suitable_IDs)
    suitable_IDs.columns=['Class_label', 'count_ED', 'ID']

    suitable_IDs['New_val']=suitable_IDs['Class_label'].replace(consts.MOLCA_Label_Codes).astype(str)
    rec_rules=suitable_IDs['ID'].astype(str)+" = "+suitable_IDs['New_val'].astype(str)+" "+suitable_IDs['Class_label'].astype(str)

    rec_rules=pd.concat([rec_rules, pd.Series("* = NULL")])
    print(f"[DEBUG]Reclassified rules for tile {tid}:\n{rec_rules}")
    print("Number of reclassified rules:", len(rec_rules))
    tmp_rec_rules_path=f"temp_rec_{cp_name}_{molca_name}.txt"
    rec_rules.to_csv(tmp_rec_rules_path, header=False, index=False)

    #3. Extraction of agreement combinations. The cross-product was reclassified into the MOLCA.
    # Note: each `cp_name` is isolated, so the `r.reclass` will not be applied in the same raster if in the parallization environment.
    run_command("r.reclass", input=cp_name, output=molca_name, rules=tmp_rec_rules_path, overwrite=True)
    os.remove(tmp_rec_rules_path)
    output_map_names.append(molca_name)
    
    if molca_dir is not None:
        make_sure_dir_exist(molca_dir)
        print(f"Export molca {molca_name} to {molca_dir}")
        out_path = os.path.join(molca_dir, f"{molca_name}.tif")
        export_raster_from_grassdb(raster_map=molca_name, out_path=out_path, target_no_data=consts.DEFAULT_TARGET_NO_DATA, color_rule_file=consts.MOLCA_Legend_Colormap_rule_path)
        # generate some graphs
        code_labels = {int(v): k for k, v in label_codes.items()}
        vis_raster_class_dist(out_path, code_labels, stat_dir)
    # output for debug
    if consts.LOG_LEVEL == 'DEBUG':
        for ds in dss:
            if ds == 'Value': continue
            export_raster_from_grassdb(raster_map=ds, out_path=os.path.join(stat_dir, f"{ds}.tif"), target_no_data=consts.DEFAULT_TARGET_NO_DATA, color_rule_file=consts.MOLCA_Legend_Colormap_rule_path)
    else:
        print(f"Current log level is {consts.LOG_LEVEL}, ignore.")

    return True, output_map_names, used_eds

def molca_generation_v2(tid, dss, region, **kws):
    """MOLCA generation (logic in phase 2)

    Args:
        tid (str): tile id
        dss (list): list of dataset name which have the same legend
        region (str or dict): region setting, str means raster name; dict means region parameters
        kws:
            target_no_data: no data value (default consts.DEFAULT_TARGET_NO_DATA)
            label_codes: dict of class label -> class code
            stat_dir: where to save temporary stats
            molca_dir: where to save the generated MOLCA
            binary_ds: list of binary dataset names (label encoded as 'ClassA', 'Non-ClassA', etc.)

    Returns:
        bool: indicate if the MOLCA is generated or not
    """
    print(f"[DEBUG]kws: {kws}")
    target_no_data = kws.get('target_no_data', consts.DEFAULT_TARGET_NO_DATA)
    label_codes = kws.get('label_codes', consts.MOLCA_Label_Codes)
    stat_dir = kws.get('stat_dir', '.')
    molca_dir = kws.get('molca_dir', None)
    binary_ds = kws.get('binary_ds')      # binary map names: same size/resolution
    binary_maps, multi_maps = divide_dss_multi_binary(dss, binary_ds)
    
    output_map_names = []
    cp_name, molca_name = f"MOLCA_{tid}", f"MOLCA_{tid}_F"
    #0. Set region
    # Update in 20260113: support both str and dict for region. Currently, str means raster name; dict means region parameters and it is used for vector region setting
    if isinstance(region, str):
        run_command("g.region", raster=region)
    elif isinstance(region, dict):
        run_command("g.region", **region)
    #1. Computation of Cross Product. A cross-product was computed from the non-reference datasets, which generated a raster map with different values representing combinations of class values found within the input layers.
    if len(dss) < 2:
        # FIX in 20260608: add this check for avoiding error "Must specify 2 or more input maps" when running "r.cross"
        print(f"[WARNING] Not enough datasets to compute cross product, only {len(dss)} datasets found")
        return False, [], {}
    run_command("r.cross", input=dss, output=cp_name, overwrite=True)
    output_map_names.append(cp_name)

    #2. Identification of agreement combinations. The cross-product labels were analyzed to identify agreement labels, which were defined as labels that appeared consistently across all input HRLCs or at least two HRLCs, with other labels considered null. The agreement labels and their associated values were converted into reclassification rules.
    cp_combinations=pd.DataFrame(parse_command("r.category", map=cp_name,separator="; ").keys())
    try:
        if cp_combinations.empty:
            print(tid+" has no pixels in agreement cp_combinations is empty!!)")
            # save cp_name to stat_dir for debugging
            cp_combinations.to_csv(os.path.join(stat_dir, f"tmp_{cp_name}_cp_combinations.csv"), index=False)
            return False, [], {}

        cp_combinations=cp_combinations[0].str.split("; ", expand=True)
        dss.insert(0, 'Value')
        col_names=dss
        cp_combinations.columns=col_names
        list_combinations=cp_combinations.set_index('Value')
        print(f"[DEBUG] list_combinations: \n{list_combinations}")
        list_combinations.to_csv(os.path.join(stat_dir, f"tmp_{cp_name}_list_combinations_molca.csv"))
        used_eds = list_combinations.replace(to_replace='NULL', value=pd.NA).count().to_dict()
    except Exception as e:
        print(f"[DEBUG] ERROR IN PARSING CP COMBINATIONS FOR TILE {tid}. cp_combinations: \n{cp_combinations}\nDetails: ")
        print(traceback.format_exc())
        raise e
    
    # extraction of agreement combinations
    # create an empty list where to store IDs for which all maps show the same class
    lc_classes = [ele[0] for ele in sorted(label_codes.items(), key=lambda kv: (kv[1], kv[0]))]
    non_lc_classes = [f"Non_{lc}" for lc in lc_classes]
    
    suitable_IDs=[]
    # initial statistics of nodata
    nodata_stats_ds = defaultdict(int)       # in terms of datasets
    nodata_stats_class = defaultdict(int)    # in terms of lc classes
    nodata_stats_combo = defaultdict(int)    # in terms of combinations
    nodata_stats_ds_classdist = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))  # in terms of datasets and class distribution
    for row_ID, row in list_combinations.iterrows():
        N = len([k for k, v in row.to_dict().items() if v != 'NULL' and k in multi_maps])
        if N < 2: continue # number of existing multi-class lc maps should not less than 2
        list_all=list(row)
        # handle XX and Non_XX
        replacements = {ele: 'NULL' for ele in non_lc_classes} # default: Non_XX -> NULL
        for non_xx in non_lc_classes:
            xx = non_xx[len("Non_"):]
            if xx in lc_classes:
                if (xx in list_all) & (non_xx in list_all): # if both XX and Non_XX appear, keep this Non_XX
                    #print(f"Find pair {xx} and {non_xx}")
                    replacements.pop(non_xx, None)
                    break
                    
        replacements.update({'Water_permanent':'Water','Water_seasonal':'Water',}) # merge Water_permanent and Water_seasonal to Water
        #list_all = [replacements.get(x, x) for x in list_all]
        mapped_row = {ds: replacements.get(val, val) for ds, val in row.items()} # apply replacement. If no replacement, keep the original value. In case of 'Non_XX' not having the pair 'XX', it will keep 'Non_XX'.
        list_all = list(mapped_row.values()) # get the replaced values

        unique_IDs=np.unique(list_all, return_counts=True)
        comb=list(unique_IDs[0]) # unique lc class, including 'NULL'
        if "NULL" in comb: # drop NULL
            comb.remove('NULL')
        count=0
        if len(comb) > 0:
            count=unique_IDs[1][np.where(unique_IDs[0]==comb[0])[0][0]]
        else: print(f"Empty combination: {comb} (unique_IDs: {unique_IDs})")
        comb.append(count)
        comb.append(row_ID)
        # now var `comb` is [lc1, lc2, ..., lcN, num_lc1, row_ID]  
        #print(row_ID, len(comb),comb)
        if ((len(comb)<4) & (count>1)): # only one lc class and more than one map have this class. This means that we can assign this lc class to this pixel. In this case, var `comb` is [lc, num_lc(>1), row_ID]
            print(count)
            print(list_all)
            suitable_IDs.append(comb)
        else: # in case of disagreement, collect nodata statistics
            present = [(ds, val) for ds, val in mapped_row.items() 
                       if ds != 'Value' and val != 'NULL'] # for those datasets having data
            if len(present) == 0: continue # all NULL
            
            present_datasets = [ds for ds, _ in present]
            present_classes = [val for _, val in present]
            
            # update stats
            for ds, val in present:
                nodata_stats_ds[ds] += 1
                nodata_stats_class[val] += 1
                
            if len(present_datasets) > 1:
                nodata_stats_combo[frozenset(present_datasets)] += 1
            
            #
            counts = Counter(present_classes)
            major_class, major_count = counts.most_common(1)[0]
            #  for the dataset which disagrees with the majority, record it.
            for ds, val in present:
                if val != major_class:
                    nodata_stats_ds_classdist[ds][major_class][val] += 1
            
    #print(suitable_IDs)
    
    if len(suitable_IDs)==0:
        print(tid+" has no pixels in agreement")
        return False, [], used_eds
    
    suitable_IDs=pd.DataFrame(suitable_IDs)
    suitable_IDs.columns=['Class_label', 'count_ED', 'ID']

    suitable_IDs['New_val']=suitable_IDs['Class_label'].replace(consts.MOLCA_Label_Codes).astype(str)
    rec_rules=suitable_IDs['ID'].astype(str)+" = "+suitable_IDs['New_val'].astype(str)+" "+suitable_IDs['Class_label'].astype(str)

    rec_rules=pd.concat([rec_rules, pd.Series("* = NULL")])
    print(f"[DEBUG]Reclassified rules for tile {tid}:\n{rec_rules}")
    print("Number of reclassified rules:", len(rec_rules))
    tmp_rec_rules_path=f"temp_rec_{cp_name}_{molca_name}.txt"
    rec_rules.to_csv(tmp_rec_rules_path, header=False, index=False)

    #3. Extraction of agreement combinations. The cross-product was reclassified into the MOLCA.
    # Note: each `cp_name` is isolated, so the `r.reclass` will not be applied in the same raster if in the parallization environment.
    run_command("r.reclass", input=cp_name, output=molca_name, rules=tmp_rec_rules_path, overwrite=True)
    os.remove(tmp_rec_rules_path)
    output_map_names.append(molca_name)
    
    if molca_dir is not None:
        make_sure_dir_exist(molca_dir)
        print(f"Export molca {molca_name} to {molca_dir}")
        out_path = os.path.join(molca_dir, f"{molca_name}.tif")
        # MOD 2025-11-13: add createoptions to compress the output tif
        export_raster_from_grassdb(raster_map=molca_name, out_path=out_path, target_no_data=target_no_data, color_rule_file=consts.MOLCA_Legend_Colormap_rule_path, createopt=consts.DEFAULT_CREATEOPT_GRASS)
        # generate some graphs
        #code_labels = {int(v): k for k, v in label_codes.items()}
        #vis_raster_class_dist(out_path, code_labels, stat_dir)
    # output for debug
    if consts.LOG_LEVEL.upper() == 'DEBUG':
        for ds in dss:
            if ds == 'Value': continue 
            # MOD 2025-11-13: add createoptions to compress the output tif
            export_raster_from_grassdb(raster_map=ds, out_path=os.path.join(stat_dir, f"{ds}.tif"), target_no_data=target_no_data, color_rule_file=consts.MOLCA_Legend_Colormap_rule_path, createopt=consts.DEFAULT_CREATEOPT_GRASS) 
    else:
        print(f"Current log level is {consts.LOG_LEVEL}, ignore.")
        
    # save nodata stats
    pd.Series(nodata_stats_ds).sort_values(ascending=False).to_csv(os.path.join(stat_dir, f"{tid}_nodata_stats_ds.csv"))
    pd.Series(nodata_stats_class).sort_values(ascending=False).to_csv(os.path.join(stat_dir, f"{tid}_nodata_stats_class.csv"))
    combo_list = [{"datasets": ",".join(sorted(list(k))), "count": v}
                  for k, v in nodata_stats_combo.items()]
    if combo_list:
        pd.DataFrame(combo_list).sort_values("count", ascending=False).to_csv(os.path.join(stat_dir, f"{tid}_nodata_stats_combo.csv"), index=False)
    else:
        pd.DataFrame(combo_list).to_csv(os.path.join(stat_dir, f"{tid}_nodata_stats_combo.csv"), index=False)
    ## dataset × majority_class -> wrong_class counts
    rows = []
    all_wrong_classes = set()
    for ds, maj_dict in nodata_stats_ds_classdist.items():
        for maj_class, wrong_dict in maj_dict.items():
            row = {"Dataset": ds, "MajorityClass": maj_class}
            for wrong_class, cnt in wrong_dict.items():
                row[wrong_class] = cnt
                all_wrong_classes.add(wrong_class)
            rows.append(row)

    if len(rows) > 0:
        df_cond = pd.DataFrame(rows)
        df_cond = df_cond.fillna(0).astype({c: int for c in df_cond.columns if c not in ['Dataset', 'MajorityClass']})
        df_cond.to_csv(os.path.join(stat_dir, f"{tid}_nodata_stats_ds_majority_vs_wrongclass.csv"), index=False)
    else:
        # generate an empty one to make it consistent
        pd.DataFrame(columns=["Dataset", "MajorityClass"]).to_csv(os.path.join(stat_dir, f"{tid}_nodata_stats_ds_majority_vs_wrongclass.csv"), index=False)

    return True, output_map_names, used_eds


@timing
def MOLCA(rr_matcher_fpath, clsfied_rec_rule, ref_rec_rules, preprocessors, clsfied_column_name='CCI_location', ref_column_name='Existing_data_location', stat_dir=None, only_tiles=None, target_no_data=consts.DEFAULT_TARGET_NO_DATA, **kws):
    """MOLCA creation based on the reference datasets, and calculate the error matrix between the classified data and MOLCA if needed.

    Args:
        rr_matcher_fpath (str): csv file path to the tile matching result
        clsfied_rec_rule (str): reclassification rule file path which converts the legend of classfied data to MOLCA legend
        ref_rec_rules (str): reclassification rule file folder path which converts the legends of reference data to MOLCA legend
        clsfied_column_name (str, optional): column name of the classified data in the macher file. Defaults to 'CCI_location'.
        ref_column_name (str, optional): column name of the reference data in the matcher file. Defaults to 'Existing_data_location'.
        stat_dir (str, optional): path to save the static information, including error matrix file. None means that the error matrix generation will skip. Defaults to None.
    """    
    map_generator_params = {"target_no_data": target_no_data, "stat_dir": stat_dir, "molca_dir": kws.get("molca_dir", None), "binary_ds": kws["binary_ds"]}
    return molcx_generator(
        rr_matcher_fpath, preprocessors,
        molca_generation_v2, map_generator_params, ref_rec_rules, clsfied_rec_rule,
        clsfied_column_name, ref_column_name, stat_dir, only_tiles, **kws)

