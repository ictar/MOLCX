'''
 * @author QiongjieX
 * @email qiongjie.xu@polimi.it
 * @create date 2024-07-10 14:52:11
 * @modify date 2024-07-10 14:52:11
 * @desc Map of Land Cover Agreement (MOLCA) generation
'''
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from grass.script import run_command, parse_command
import numpy as np 
import pandas as pd
from utils.timing import timing
from molcx.data_harmonization import *
from molcx.generator import molcx_generator

MOLCA_label_vals={'Shrubland':5, 'Grassland':7, 'Cropland':8, 'Built-up':13, 'Bareland':12, 'Permanent_ice_and_snow':16, 'Water':15, 'Wetland':9, 'Lichens_and_mosses':11,'Forest':20}

def molca_generation(tid, dss, **kws):
    """MOLCA generation

    Args:
        tid (str): tile id
        dss (list): list of dataset name which have the same legend
        cp_name (str): name of the cross product
        molca_name (str): name of the MOLCA

    Returns:
        bool: indicate if the MOLCA is generated or not
    """
    output_map_names = []
    cp_name, molca_name = "MOLCA_{tid}", "MOLCA_{tid}_F"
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
    
    # extraction of agreement combinations
    # create an empty list where to store IDs for which all maps show the same class
    suitable_IDs=[]
    # get list of IDs
    row_IDs=list(list_combinations.index.values)
    
    for row_ID in row_IDs:
        list_all=list(list_combinations.loc[row_ID, :])
        if ("Built-up" in list_all) & ("Non_Built-up" in list_all):
            replacements = { 'Non-water':'NULL', 'Water_permanent':'Water','Water_seasonal':'Water','Non-forest':'NULL'}
            list_all = [replacements.get(x, x) for x in list_all]
            #print("Built-up",list_all)
        elif ("Water" in list_all) & ("Non-water" in list_all):
            replacements = {'Non_Built-up':'NULL', 'Water_permanent':'Water','Water_seasonal':'Water','Non-forest':'NULL'}
            list_all = [replacements.get(x, x) for x in list_all]
            #print("Water",list_all)
        elif ("Forest" in list_all) & ("Non-forest" in list_all):
            replacements = {'Non_Built-up':'NULL', 'Non-water':'NULL', 'Water_permanent':'Water','Water_seasonal':'Water'}
            list_all = [replacements.get(x, x) for x in list_all]
            #print("Forest",list_all)
        else:
            replacements = {'Non_Built-up':'NULL', 'Non-water':'NULL', 'Water_permanent':'Water','Water_seasonal':'Water','Non-forest':'NULL'}
            list_all = [replacements.get(x, x) for x in list_all]

        unique_IDs=np.unique(list_all, return_counts=True)
        comb=list(unique_IDs[0])
        if "NULL" in comb:
            comb.remove('NULL')
        count=unique_IDs[1][np.where(unique_IDs[0]==comb[0])[0][0]]
        comb.append(count)
        comb.append(row_ID)
        #print(row_ID, len(comb),comb)
        if ((len(comb)<4) & (count>1)):
            print(count)
            print(list_all)
            suitable_IDs.append(comb)
    #print(suitable_IDs)
    
    if len(suitable_IDs)==0:
        print(tid+" has no pixels in agreement")
        return False
    
    suitable_IDs=pd.DataFrame(suitable_IDs)
    suitable_IDs.columns=['Class_label', 'count_ED', 'ID']

    suitable_IDs['New_val']=suitable_IDs['Class_label'].replace(MOLCA_label_vals)
    rec_rules=suitable_IDs['ID'].astype(str)+" = "+suitable_IDs['New_val'].astype(str)+" "+suitable_IDs['Class_label'].astype(str)

    rec_rules=pd.concat([rec_rules, pd.Series("* = NULL")])
    print(len(rec_rules))
    tmp_rec_rules_path="temp_rec.txt"
    rec_rules.to_csv(tmp_rec_rules_path, header=False, index=False)

    #3. Extraction of agreement combinations. The cross-product was reclassified into the MOLCA.
    run_command("r.reclass", input=cp_name, output=molca_name, rules=tmp_rec_rules_path, overwrite=True)
    os.remove(tmp_rec_rules_path)
    output_map_names.append(molca_name)

    return True, output_map_names


@timing
def MOLCA(rr_matcher_fpath, clsfied_rec_rule, ref_rec_rules, clsfied_column_name='CCI_location', ref_column_name='Existing_data_location', stat_dir=None, only_tiles=None):
    """MOLCA creation based on the reference datasets, and calculate the error matrix between the classified data and MOLCA if needed. Written based on "CINECA_processing_and_data\Static_products_processing\MOLCA_only_Amazon\MOLCA_creation_and_accuracy_assessment.py" in Phase 1. 

    Args:
        rr_matcher_fpath (str): csv file path to the tile matching result
        clsfied_rec_rule (str): reclassification rule file path which converts the legend of classfied data to MOLCA legend
        ref_rec_rules (str): reclassification rule file folder path which converts the legends of reference data to MOLCA legend
        clsfied_column_name (str, optional): column name of the classified data in the macher file. Defaults to 'CCI_location'.
        ref_column_name (str, optional): column name of the reference data in the matcher file. Defaults to 'Existing_data_location'.
        stat_dir (str, optional): path to save the static information, including error matrix file. None means that the error matrix generation will skip. Defaults to None.
    """    
    map_generator_params = {}
    return molcx_generator(
        rr_matcher_fpath, 
        molca_generation, map_generator_params, ref_rec_rules, clsfied_rec_rule,
        clsfied_column_name, ref_column_name, stat_dir, only_tiles)

