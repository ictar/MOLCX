import os
import pandas as pd
from datasets.molca import MOLCA
from error_matrix import sum_error_matrix
from indices import OA_PA_UA

def validator(em_dir, out_dir, ds_name, classes_names=None):
    # Calculate the overall Error Matrix
    error_matrix = sum_error_matrix(em_dir, out_path=os.path.join(out_dir, f"{ds_name}_overall.csv"), classes_names=classes_names)
    # Calculate the indices
    return OA_PA_UA(error_matrix, ds_name)
    
def molca_validator(em_dir, out_dir):
    """For MOLCA. Writen based on Phase1\CINECA_processing_and_data\Static_products_processing\Africa_v2\Sum_same_name_matrices.py

    Args:
        em_dir (str): path to the error matrix dir
        out_dir (str): path to the output dir
    """ 
    
    out_OA, out_PU = validator(em_dir, out_dir, "MOLCA", MOLCA.get_classes_names())
    out_PU.to_csv(os.path.join(out_dir, "UA_PA.csv"))
    out_OA.to_csv(os.path.join(out_dir, "OA.csv"))
    
def clf_refs_validator(em_dir, classes_dir, ref_dsnames, out_dir):
    """For the classified dataset the the reference datasets. Writen based on Phase1\CINECA_processing_and_data\Static_products_processing\Africa_v2\Sum_same_name_matrices_v2.py

    Args:
        em_dir (str): path to the error matrix dir
        classes_dir (str): path to the classes dicts
        ref_dsnames (list): a list of the reference dataset names
        out_dir (str): path to the output dir
    """    
    outs_OA=pd.DataFrame(columns=['OA'])
    outs_PU=pd.DataFrame()
    
    for ds_name in ref_dsnames:
        # load classes information
        cls_dict_filename=ds_name.split("_")[0]
        cls_dict=pd.read_csv(os.path.join(classes_dir, cls_dict_filename+".csv"), usecols=[2,3])
        classes_names=(dict(zip(cls_dict['Value'],cls_dict['Label'])))
        out_OA, out_PU = validator(em_dir, out_dir, ds_name, classes_names)
        outs_OA = outs_OA.append(out_OA)
        outs_PU = outs_PU.append(out_PU)
        
    outs_PU.to_csv(os.path.join(out_dir, "UA_PA.csv"))
    outs_OA.to_csv(os.path.join(out_dir, "OA.csv"))
    
    