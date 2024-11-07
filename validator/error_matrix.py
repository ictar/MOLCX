import os, glob
import pandas as pd
from grass.script import parse_command

def error_matrix(layers, em_dir, name):
    """Calculate the error matrix between the given layers. Written based on "CINECA_processing_and_data\Static_products_processing\MOLCA_only_Amazon\MOLCA_creation_and_accuracy_assessment.py" in Phase 1. 

    Args:
        layers (tuple): a tuple of layer which used as the input to calculate the error matrix
        em_dir (str): path to save the error matrix file.
        name (str): name of the error matrix file
    """    
    raw_error_matrix=pd.DataFrame(parse_command("r.stats", input=layers, flags='clnN', overwrite=True).keys())
    raw_error_matrix_expand=raw_error_matrix[0].str.split(" ", expand=True)
    raw_error_matrix_expand.columns=['Classification_value', 'Classification_label', 'Reference_value', 'Reference_label', 'Count']
    raw_error_matrix_expand['Count'] = raw_error_matrix_expand['Count'].astype(int)
    # compute error matrix using pivot function of pandas. It creates cross tabulation of our data
    error_matrix1 = raw_error_matrix_expand.pivot(index='Classification_label',columns='Reference_label', values='Count')
    error_matrix1.index.name=name
    
    #some classes might be missing in one or the other dataset while for further computation our matrix has to be squared. To solve this we (reference: Phase1\CINECA_processing_and_data\Static_products_processing\Africa_v2\MOA_compute\Static_EM_calc_MOA.py):
    #extract all index values
    cls_cat=error_matrix1.index.values
    #extract all columns values (classes of existing dataset)
    ref_cat=error_matrix1.columns.values
    #make union of index and column values
    cats=(list(set(ref_cat) | set(cls_cat)))
    #reindex error matrix so that it has missing columns and fill the emtpy cells with 0.00000001
    error_matrix=error_matrix1.reindex(index=cats, columns=cats, fill_value=0.00000001)
  
    # check if the dir exists
    if not os.path.exists(em_dir):
        os.makedirs(em_dir)
        print("created folder:", em_dir)
        
    error_matrix.to_csv(f"{em_dir}{name}.csv")
    
def sum_error_matrix(em_dir, out_path=None, classes_names=None):
    # Overall Error Matrix
    EMs_paths=glob.glob(f"{em_dir}*.csv")
    error_matrix=pd.DataFrame()
    for path in EMs_paths:
        open_em=pd.read_csv(path, index_col=0)
        open_em=open_em.astype(float).round(0)
        print(open_em)
        error_matrix = error_matrix.add(open_em, fill_value=0)

    if out_path:
        error_matrix.to_csv(out_path)
        
    if classes_names:
        error_matrix.columns=error_matrix.columns.astype(float)
        error_matrix=error_matrix.rename(classes_names, axis=1)
        error_matrix=error_matrix.rename(classes_names, axis=0)
        
    error_matrix=error_matrix.sort_index(axis=0)
    error_matrix=error_matrix.sort_index(axis=1)

    return error_matrix