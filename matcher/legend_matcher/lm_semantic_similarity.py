############ Method 2: Based on Semantic Affinity Scores   ############  
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
import time
import numpy as np
import pandas as pd

from pathlib import Path
from colorama import Fore, Style

from sentence_transformers import SentenceTransformer, util
from sklearn.metrics.pairwise import cosine_similarity

from sklearn.metrics import confusion_matrix

from lm_utils import global_matching_consensus_graph_based, parse_args, generate_bidirectional_matches_between_two_map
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
def lm_sas(map_list, res_dir, model_name='sentence-transformers/all-MiniLM-L12-v2', threshold=0.5):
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
                
                # Save individual best matches to CSV
                AtoB_map_res_path = os.path.join(res_dir, f"{map1['name']}_{map2['name']}_mapping_result_sas.csv")
                if map1_best_matches: pd.DataFrame(map1_best_matches).to_csv(AtoB_map_res_path, index=False)
                else: pd.DataFrame(map1_best_matches, columns=[map1_class_code_str, map1_label_str, map2_class_code_str, map2_label_str, "Score"]).to_csv(AtoB_map_res_path, index=False)
                
                BtoA_map_res_path = os.path.join(res_dir, f"{map2['name']}_{map1['name']}_mapping_result_sas.csv")
                if map2_best_matches: pd.DataFrame(map2_best_matches).to_csv(BtoA_map_res_path, index=False)
                else: pd.DataFrame(map2_best_matches, columns=[map2_class_code_str, map2_label_str, map1_class_code_str, map1_label_str, "Score"]).to_csv(BtoA_map_res_path, index=False)
                
                # bidirectional matches
                bi_matches_df = generate_bidirectional_matches_between_two_map(AtoB_map_res_path, BtoA_map_res_path, map1['name'], map2['name'], os.path.join(res_dir, f"{map1['name']}_{map2['name']}_mut_mapping_result_sas.csv"))

                pairwise_matches[(map1['name'], map2['name'])] = bi_matches_df.to_dict('records')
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

# semantic-based legend matching based on one map
def lm_sas_based_on_one_map(input_file, res_dir, model_name='sentence-transformers/all-MiniLM-L12-v2', threshold=0.5, top_n=3):
    make_sure_dir_exist(res_dir)
    # Load the model for embedding calculation
    model = SentenceTransformer(model_name)
    # read all sheets
    xls = pd.ExcelFile(input_file)
    sheets = [sheet for sheet in xls.sheet_names if sheet.startswith("CCI_") and sheet.strip() != 'CCI_']
    # result information
    output_file = os.path.join(res_dir, f"{Path(input_file).stem}_result_{int(time.time())}.xlsx")
    writer = pd.ExcelWriter(output_file, engine="openpyxl")
    # handle each pair
    ret_res = {}
    for sheet in sheets:
        try:
            print(f"Processing {sheet}...")
            # read information
            df = pd.read_excel(xls, sheet_name=sheet)
            map_name = sheet[len('CCI_'):].strip() 
            map_class_code_col = f"{map_name}_Class_Code"
            map_class_label_col = f"{map_name}_Class_Label"
            map_class_desc_col = f"{map_name}_Class_Description"
            
            # combine Class_Label and Class_Description
            df["CCI_Text"] = df["CCI_Class_Label"].astype(str) + " " + df["CCI_Class_Description"].astype(str)
            df["Map_Text"] = df[map_class_label_col].astype(str) + " " + df[map_class_desc_col].astype(str)


            # get embeddings
            cci_embeddings = model.encode(df["CCI_Text"].tolist(), convert_to_tensor=True)
            map_embeddings = model.encode(df["Map_Text"].tolist(), convert_to_tensor=True)

            # calculate similarity matrix
            similarity_matrix = util.pytorch_cos_sim(cci_embeddings, map_embeddings).cpu().numpy()

            # parse matching result
            results = []
            manual_labels = []
            predicted_labels = []
            for i, cci_code in enumerate(df["CCI_Class_Code"]):
                top_n_indices = np.argsort(similarity_matrix[i])[::-1][:top_n]
                top_n_similarities = similarity_matrix[i][top_n_indices]

                # get Top-N  {map_name}_Class_Code and {map_name}_Class_Label
                top_n_map_codes = df.iloc[top_n_indices][map_class_code_col].tolist()
                top_n_map_labels = df.iloc[top_n_indices][map_class_label_col].tolist()

                valid_matches = [(code, label) for code, label, score in zip(top_n_map_codes, top_n_map_labels, top_n_similarities) if abs(score) >= threshold]


                # calculate Agreement（人工匹配是否出现在 Top-N 内）
                manual_match = df.iloc[i][map_class_code_col]
                manual_match_label = df.iloc[i][map_class_label_col]
                agreement = int(manual_match in [ele[0] for ele in valid_matches])

                results.append([
                    cci_code, df.iloc[i]["CCI_Class_Label"], df.iloc[i]["CCI_Class_Description"],
                    manual_match, df.iloc[i][map_class_label_col],
                    top_n_map_codes, top_n_map_labels, top_n_similarities, agreement
                ])

                # record manual match and semantic-based match
                #print(f"Compare {manual_match_label} and {valid_matches} ")
                manual_labels.append(str(manual_match_label))
                if agreement:
                    for ele in valid_matches:
                        if ele[0] == manual_match:
                            predicted_labels.append(ele[1])
                            break
                else: predicted_labels.append("Unmatched")

            # convert to DataFrame
            result_df = pd.DataFrame(results, columns=[
                "CCI_Class_Code", "CCI_Class_Label", "CCI_Class_Description",
                "Manual_Match_Code", "Manual_Match_Label",
                "Top_N_Match_Codes", "Top_N_Match_Labels", "Top_N_Similarities", "Agreement"
            ])

            # calculate Agreement Ratio
            agreement_ratio = result_df["Agreement"].sum() / len(result_df)
            print(f"Agreement Ratio for {sheet}: {agreement_ratio:.2%}")
            ret_res[sheet] = {'Agreement_Ratio': agreement_ratio}

            # === calculate Confusion Matrix ===
            unique_classes = sorted(set(manual_labels + predicted_labels))
            conf_matrix = confusion_matrix(manual_labels, predicted_labels, labels=unique_classes)

            # convert to DataFrame
            conf_matrix_df = pd.DataFrame(conf_matrix, index=unique_classes, columns=unique_classes)
            
            # === calculate OA, PA, UA ===
            total_samples = conf_matrix.sum()
            correct_predictions = np.trace(conf_matrix)  # 对角线之和

            # Overall Accuracy (OA)
            OA = correct_predictions / total_samples if total_samples > 0 else 0

            # Producer's Accuracy (PA) & User's Accuracy (UA)
            PA = np.diag(conf_matrix) / conf_matrix.sum(axis=1, where=(conf_matrix.sum(axis=1) != 0))  # 避免除零
            UA = np.diag(conf_matrix) / conf_matrix.sum(axis=0, where=(conf_matrix.sum(axis=0) != 0))  # 避免除零

            pa_series = pd.Series(PA, index=unique_classes, name="PA").fillna(0)
            ua_series = pd.Series(UA, index=unique_classes, name="UA").fillna(0)

            # save result
            result_df.to_excel(writer, sheet_name=sheet, index=False)
            # === save similarity matrix ===
            cci_class_codes = df["CCI_Class_Code"].tolist()
            map_class_codes = df[map_class_code_col].tolist()

            # create DataFrame，row is CCI class，column is {map_name} class
            similarity_df = pd.DataFrame(similarity_matrix, index=cci_class_codes, columns=map_class_codes)

            # save
            similarity_df.to_excel(writer, sheet_name=f"{sheet}_SM")

            # === save Confustion Matrix ===
            conf_matrix_df.to_excel(writer, sheet_name=f"{sheet}_CM")

            # === Save OA, PA, UA ===
            accuracy_df = pd.DataFrame({"OA": [OA]})
            accuracy_df = accuracy_df._append(pa_series)._append(ua_series)
            accuracy_df.to_excel(writer, sheet_name=f"{sheet}_Idx")
        except Exception as e:
            print(f"Handle sheet {sheet} error: {e}")

    writer.close()
    print(f"Results saved to {output_file}")
    print(pd.DataFrame(ret_res).transpose())
    return ret_res


if __name__ == '__main__':
    # Usage: python lm_semantic_similarity.py --config "C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCAP\matcher\legend_matcher\yaml\local.win.yaml"
    #args = parse_args()
    #lmcfg.init_config(args.config)
    #print(f"Is config init? {lmcfg.Is_Config_Initiated}\nBase Data Path: {lmcfg.Map_Data_Base_Dir}")
    #map_list = [m for m in lmcfg.Map_List if m.get('tif_dir')]
    #lm_sas(map_list, lmcfg.SS_Result_Dir, model_name=lmcfg.STModel_Name)
    manual_match_xls = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\Processing_and_data_descriptions\Legend_matching\ensemble_method\crosswalk_withCCIHRLC\manul_legend_matching_v1.0.xlsx"
    res_dir = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\Processing_and_data_descriptions\Legend_matching\ensemble_method\crosswalk_withCCIHRLC"
    lm_sas_based_on_one_map(manual_match_xls, res_dir, model_name='sentence-transformers/all-MiniLM-L12-v2', threshold=0.1, top_n=3)