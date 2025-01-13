############ Method 2: Based on Semantic Affinity Scores   ############  
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))

import numpy as np
import pandas as pd

from colorama import Fore, Style

from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

from lm_utils import global_matching_consensus_graph_based, parse_args
import lm_config as lmcfg

from utils.timing import timing
from utils.path import make_sure_dir_exist
from utils.process_bar import print_progress_bar

# Load and process legend data
def load_and_embed(legend_path, model):
    data = pd.read_csv(legend_path)
    # Combine Label and Description
    data['text'] = data.apply(lambda row: row['Label'] if pd.isna(row['Description']) else f"{row['Label']}. {row['Description']}", axis=1)
    # Generate embeddings for each entry
    embeddings = model.encode(data['text'].tolist(), convert_to_numpy=True)
    return data, embeddings

@timing     
def lm_based_on_semantic_affinity_scores(map_list, res_dir, model_name='sentence-transformers/all-MiniLM-L12-v2', threshold=0.5):
    make_sure_dir_exist(res_dir)
    # Load the model for embedding calculation
    model = SentenceTransformer(model_name)
    # Store mutual matches for each pair of maps
    num_maps = len(map_list)
    embeddings = []
    pairwise_matches = {}
    # Load and embed
    for idx in range(num_maps):
        try:
            embeddings.append(load_and_embed(map_list[idx]['legend_path'], model))
            print_progress_bar(idx+1, num_maps, "[Load and embed legend] Progress:")
        except Exception as e:
            print(f"[Error] map {map_list[idx]['name']}: {e}")
            raise e

    # Iterate through each distinct map pair
    iter_i = 1
    for i in range(num_maps):
        for j in range(i + 1, num_maps):
            try:
                # Load data and embeddings for both maps
                map1, map2 = map_list[i], map_list[j]
                data1, embeddings1 = embeddings[i]
                data2, embeddings2 = embeddings[j]
                
                # Calculate cosine similarity between every class pair from map1 and map2
                # Note: using the cosine_similarity here to support compatibility with different embedding moels
                similarity_matrix = cosine_similarity(embeddings1, embeddings2)
                # save
                pd.DataFrame(similarity_matrix, index=data1['Class Code'], columns=data2['Class Code']).to_csv(os.path.join(res_dir, f"{map1['name']}_{map2['name']}_similarity_matrix.csv"))
                
                # For each class in map1, find the best match in map2
                map1_class_code_str, map1_label_str = f"{map1['name']}_Class_Code", f"{map1['name']}_Label"
                map2_class_code_str, map2_label_str = f"{map2['name']}_Class_Code", f"{map2['name']}_Label"
                map1_best_matches = [
                    {
                        map1_class_code_str: data1.iloc[idx1]['Class Code'],
                        map1_label_str: data1.iloc[idx1]['Label'],
                        map2_class_code_str: data2.iloc[np.argmax(similarity_matrix[idx1])]['Class Code'],
                        map2_label_str: data2.iloc[np.argmax(similarity_matrix[idx1])]['Label'],
                        "Score": similarity_matrix[idx1, np.argmax(similarity_matrix[idx1])]
                    }
                    for idx1 in range(len(data1)) if similarity_matrix[idx1, np.argmax(similarity_matrix[idx1])] >= threshold
                ]
                
                # For each class in map2, find the best match in map1
                map2_best_matches = [
                    {
                        map2_class_code_str: data2.iloc[idx2]['Class Code'],
                        map2_label_str: data2.iloc[idx2]['Label'],
                        map1_class_code_str: data1.iloc[np.argmax(similarity_matrix[:, idx2])]['Class Code'],
                        map1_label_str: data1.iloc[np.argmax(similarity_matrix[:, idx2])]['Label'],
                        "Score": similarity_matrix[np.argmax(similarity_matrix[:, idx2]), idx2]
                    }
                    for idx2 in range(len(data2)) if similarity_matrix[np.argmax(similarity_matrix[:, idx2]), idx2] >= threshold
                ]
                
                # Filter for mutual best matches and add the similarity score
                mutual_matches = [
                    {
                        map1_class_code_str: class1[map1_class_code_str],
                        map1_label_str: class1[map1_label_str],
                        map2_class_code_str: class1[map2_class_code_str],
                        map2_label_str: class1[map2_label_str],
                        f'Score ({map1['name']}-{map2['name']})': class1['Score'],
                        f'Score ({map2['name']}-{map1['name']})': class2['Score'],
                    }
                    for class1 in map1_best_matches
                    for class2 in map2_best_matches
                    if (class1[map1_class_code_str] == class2[map1_class_code_str] and
                        class1[map2_class_code_str] == class2[map2_class_code_str])
                ]

                # Save individual best matches to CSV
                pd.DataFrame(map1_best_matches).to_csv(os.path.join(res_dir, f"{map1['name']}_{map2['name']}_mapping_result_sas.csv"), index=False)
                pd.DataFrame(map2_best_matches).to_csv(os.path.join(res_dir, f"{map2['name']}_{map1['name']}_mapping_result_sas.csv"), index=False)

                # Save mutual matches to CSV
                #20250113 Fix: handle empty mutual matches
                mutual_matches_df = pd.DataFrame(mutual_matches, columns=[map1_class_code_str, map1_label_str, map2_class_code_str, map2_label_str, f'Score ({map1['name']}-{map2['name']})', f'Score ({map2['name']}-{map1['name']})'])
                mutual_matches_df.to_csv(os.path.join(res_dir, f"{map1['name']}_{map2['name']}_mut_mapping_result_sas.csv"), index=False)

                pairwise_matches[(map1['name'], map2['name'])] = mutual_matches
            except Exception as e:
                print(Fore.RED, f"Handle {map_list[i]['name']} and {map_list[j]['name']} error: {e}")
                print(Style.RESET_ALL)
            
            iter_i += 1
            print_progress_bar(iter_i, num_maps*(num_maps-1)//2, '[Calculate Semantic Similarity] Progress: ')

    # graph-based matching consensus
    global_matchings = global_matching_consensus_graph_based(pairwise_matches,
        os.path.join(res_dir, "legend_matching_graph_sas.gexf"),
        os.path.join(res_dir, "global_legend_matching_groups_sas.csv")
    )
    print("Global Matchings:\n", global_matchings)

if __name__ == '__main__':
    args = parse_args()
    lmcfg.init_config(args.config)
    print(f"Is config init? {lmcfg.Is_Config_Initiated}\nBase Data Path: {lmcfg.Map_Data_Base_Dir}")
    map_list = [m for m in lmcfg.Map_List if m.get('tif_dir')]
    lm_based_on_semantic_affinity_scores(map_list, lmcfg.SS_Result_Dir, model_name=lmcfg.STModel_Name)