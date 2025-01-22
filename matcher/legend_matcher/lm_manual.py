import os
import pandas as pd

from colorama import Fore, Style
from itertools import combinations

def convert_to_mutual_matching(csv_path, save_dir):
   total_df = pd.read_csv(csv_path) 
   # get all map names
   columns = total_df.columns
   map_names = set("_".join(col.split('_')[:-2]) for col in columns if "_" in col)
   map_combinations = list(combinations(sorted(map_names), 2))
   print(f"There are {len(map_combinations)} pairs for {len(map_names)} maps in {csv_path}")
   # iterate each pair
   for map1, map2 in map_combinations:
       print(f"Handle matching between {map1} and {map2}")
       selected_cols = [
           f"{map1}_Class_Code", f"{map1}_Label",
           f"{map2}_Class_Code", f"{map2}_Label",
       ]
       if all(col in columns for col in selected_cols):
           subset_df = total_df[selected_cols]
           # remove empty
           missing_values = subset_df[subset_df.isnull().any(axis=1)]
           if not missing_values.empty:
               print(Fore.RED, f"Rows with missing values for map pair {map1} and {map2}:")
               print(Style.RESET_ALL)
               print(missing_values)
            
           subset_df = subset_df.dropna()
           # remove duplicate
           subset_df = subset_df.drop_duplicates()
           subset_df[f"Score ({map1}-{map2})"] = 1
           subset_df[f"Score ({map2}-{map1})"] = 1
           # make sure the int
           subset_df = subset_df.astype({f"{map1}_Class_Code": "int", f"{map2}_Class_Code": "int", f"Score ({map1}-{map2})": "int", f"Score ({map2}-{map1})": "int"})
           # save
           save_path = os.path.join(save_dir, f"{map1}_{map2}_mut_mapping_result_manual.csv")
           subset_df.to_csv(save_path, index=False)
           print(f"save mutual matching result between {map1} and {map2} to {save_path}")
    
       
if __name__ == '__main__':
    csv_path = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\Processing_and_data_descriptions\Legend_matching\ensemble_method\crosswalk\raw\manul_legend_matching_v0.1.csv"
    save_dir = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\Processing_and_data_descriptions\Legend_matching\ensemble_method\crosswalk"
    convert_to_mutual_matching(csv_path, save_dir)
       