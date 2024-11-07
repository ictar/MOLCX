
import os
import glob
import pandas as pd
import geopandas as gpd
import numpy as np
from utils import timing

def OA_PA_UA(error_matrix, ds_name):
    """Calculating the overall Error Matrix, Overall Accuracy, Producer Accuracy and User Accuracy based on the Error Matrix of the single tile. Written based on "CINECA_processing_and_data\Static_products_processing\MOLCA_only_Amazon\Sum_matrices.py" in Phase 1. 

    Args:
        error_matrix (pandas.DataFrame): error matrix
        ds_name (str): name of the dataset/algorithm.
    """    
    
    outs_OA=pd.DataFrame(columns=['OA'])
    outs=pd.DataFrame()
    
    a=np.matrix(error_matrix)

    a_float1=np.nan_to_num(a)

    #substitute 0 with 0.000000001 to avoid problem of "division with 0"
    a_float1[a_float1==0]=0.00000001

    a_float=a_float1

    #compute number of pixels involved into error matrix
    n=len(a_float)*len(np.transpose(a_float))

    #compute sum of all elements in the matrix
    sum_px = round(a_float.sum(),1)

    #normalize the matrix
    a_norm = a_float/sum_px

    #compute sum of the rows
    sum_rows = a_norm.sum(axis=1)

    #compute sum of the columns
    sum_cols= a_norm.sum(axis=0)

    #Compute overall accuracy
    P0 = (np.trace(a_norm))
    outs_OA=outs_OA.append(pd.DataFrame(P0, index=[ds_name], columns=['OA']))

    #Compute producer's accuracy
    #original PA
    #PA1 = np.array(a_norm.diagonal()/sum_cols)
    #PA that takes into consideration that a class is missing in either reference or classified map
    PA1=np.array(a_norm.diagonal()/sum_cols)*np.array(a_float.diagonal()>0.01)
    PA=pd.DataFrame(PA1, columns=error_matrix.columns)
    PA['algorithm_acc_i']=ds_name+'+PA' # algorithm accuracy index
    outs=outs.append(PA.round(2))
        
    #Compute user's accuracy
    #Original UA
    UA1 = np.array(a_norm.diagonal()/np.transpose(sum_rows))
    #UA that takes into consideration that a class might be missing in reference or classified data
    UA1= np.array(a_norm.diagonal()/np.transpose(sum_rows))* np.array(a_float.diagonal()>0.01)
    UA=pd.DataFrame(UA1, columns=error_matrix.columns)
    UA['algorithm_acc_i']=ds_name+'+UA'
    outs=outs.append(UA.round(2))
    outs_OA=outs_OA.round(2)    
    outs=outs.set_index('algorithm_acc_i')
    #print(outs)
    #outs.to_csv(os.path.join(out_dir, "UA_PA.csv"))
    #outs_OA.to_csv(os.path.join(out_dir, "OA.csv"))
    return outs_OA, outs
    

@timing
def OA_csv2gpkg(oa_csv, tiles_def, out_name):
    """Convert the OA results from csv format to gpkg format. Writen based on "Phase1\CINECA_processing_and_data\Static_products_processing\Africa_v2\Final_vector.py"

    Args:
        oa_csv (str): path to the overall accuracy file in csv format
        tiles_def (str): path to the tile definition in gpkg format
        out_name (str): path to the generated oa gpkg file
    """
    df1_wgs84=gpd.read_file(tiles_def)
    df1_wgs84['Name']=df1_wgs84[df1_wgs84.columns[0]].str.split("-", expand=True)[7]
    df1_wgs84=df1_wgs84.drop_duplicates(subset=['Name'])


    OA_results=pd.read_csv(oa_csv)
    OA_results=OA_results.set_index(OA_results.columns[0])
    OA_results=OA_results.T
    OA_results=OA_results.reset_index()
    OA_results['id']=OA_results[OA_results.columns[0]].str.split("_", expand=True)[1]
    OA_results=OA_results.drop(OA_results.columns[0], axis=1)
    #Repeat the same for existing data

    df1_wgs84=df1_wgs84.set_index('Name')
    OA_results=OA_results.set_index('id')
    df_final=df1_wgs84.join(OA_results)
    #df_final=df_final[df_final['OA']>0]
    #store final DataFrame

    df_final.to_file(out_name, layer=os.path.basename(out_name).split('.')[0], driver="GPKG")