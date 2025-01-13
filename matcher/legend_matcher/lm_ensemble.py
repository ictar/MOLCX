import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
import pandas as pd
import numpy as np

from pathlib import Path
from utils.path import make_sure_dir_exist

# const
Manual_Method = "manual"
Semantic_Method = "semantic_similarity"
Cooccurence_Method = "cooccurrence_matrix"
# Step 0: load mapping result
def load_mapping_result(csv_path):
    df = pd.read_csv(csv_path)
    score_columns = [ele for ele in df.columns.tolist() if "score" in ele.lower()]
    df['Score'] = df[score_columns].mean(axis=1)
    return df

# Step 1: 合并候选匹配集
def merge_matches(matches:dict):
    for m in matches:
        matches[m]['Method'] = m
    
    combined = pd.concat(list(matches.values()), ignore_index=True)
    return combined

# Step 2: 加权评分计算
def calculate_weighted_scores(candidates, weights):
    # make sure the sum of all weights is 1
    sum_weights = sum(weights.values())
    for m in weights:
        weights[m] /=sum_weights
    # 将每种方法的权重分配给匹配
    candidates["Weighted_Score"] = candidates.apply(
        lambda row: row["Score"] * weights[row["Method"]], axis=1
    )
    return candidates

# Step 3: calculate total scores
def calculate_total_scores(candidates):
    all_columns = candidates.columns.tolist() 
    cc_columns = [ele for ele in all_columns if "class_code" in ele.lower()]
    assert len(cc_columns) == 2, f"Missing or Too many value for class code: {cc_columns}"
    cl_columns = [ele for ele in all_columns if "label" in ele.lower()]
    agg_funcs = {ele: 'first' for ele in cl_columns}
    agg_funcs['Weighted_Score'] = 'sum'
    aggregated = candidates.groupby(cc_columns).agg(
            agg_funcs
        ).reset_index()
    aggregated.rename(columns={'Weighted_Score': 'Total_Score'}, inplace=True)
    candidates = aggregated.sort_values(by="Total_Score", ascending=False)
    return candidates

# Step 4 冲突消解
def resolve_conflicts(candidates):
    cc_columns = [ele for ele in candidates.columns.tolist() if "class_code" in ele.lower()]
    assert len(cc_columns) == 2, f"Missing or Too many value for class code: {cc_columns}"
    # Create sets to track used classes from both sides
    used_classes = [set(), set()]
    resolved_matches = []
    conflict_matches = []
    # Iterate through sorted candidates and select valid matches
    for _, row in candidates.iterrows():
        #print(f"Handle row: {row} | current used classes: {used_classes}")
        if row[cc_columns[0]] not in used_classes[0] and row[cc_columns[1]] not in used_classes[1]:
            #print(f"They are not used, addit!")
            resolved_matches.append(row)
            used_classes[0].add(row[cc_columns[0]])
            used_classes[1].add(row[cc_columns[1]])
        else:
            conflict_matches.append(row)

    # Return the resolved matches as a DataFrame
    resolved_candidates = pd.DataFrame(resolved_matches, columns=candidates.columns).reset_index()
    conflict_candidates = pd.DataFrame(conflict_matches, columns=candidates.columns).reset_index()
    return resolved_candidates, conflict_candidates
    

# Step 5: 生成最终匹配表
def generate_final_table(final_matches, threshold=0.7):
    # 标记置信度不足的匹配
    final_matches["Review_Needed"] = final_matches["Total_Score"] < threshold
    return final_matches

def candidate_matching_set_creation_btw_two_map(primary_match_infos, weights, save_dir, save_prefix):
    make_sure_dir_exist(save_dir)
    matches = {}
    for match_method, info in primary_match_infos.items():
        print(f"Loading {info['csv_path']}")
        matches[match_method] = load_mapping_result(info['csv_path'])

    # step 1. 合并匹配结果
    candidates = merge_matches(matches)
    print("Combine all matches from different methods:")
    print(candidates)
    # step 2. 加权评分计算
    candidates = calculate_weighted_scores(candidates, weights)
    print("After weighting the score:")
    print(candidates)
    # Step 3: calculate the total score
    candidates = calculate_total_scores(candidates)
    print('Now we have candidates with final score:')
    print(candidates)
    # Step 4: 冲突消解
    final_matches, conflict_matches = resolve_conflicts(candidates)
    # Step 5: 生成最终匹配表
    final_table = generate_final_table(final_matches)
    # 输出最终匹配表
    print(final_table)
    # save
    final_table.to_csv(os.path.join(save_dir, f"{save_prefix}_final_mapping.csv"), index=False)
    conflict_matches.to_csv(os.path.join(save_dir, f"{save_prefix}_conflict_mapping.csv"), index=False)
    
def batch_candidate_matching_set_creation_btw_two_map(primary_match_infos_maps, weights, save_dir):
    error_pairs = {}
    for pair_name, info in primary_match_infos_maps.items():
        try:
            candidate_matching_set_creation_btw_two_map(info, weights, save_dir, pair_name)
        except Exception as e:
            print(f"Handle pair {pair_name} error: {e}")
            error_pairs[pair_name] = {'info': info, 'error': e}
    
    print(f"[Error Pairs]\n{error_pairs}")
            
        
if __name__ == '__main__':
    primary_match_infos_maps = {
        'DW_ESRI_Annual_LULC': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\DW_ESRI_Annual_LULC_mut_mapping_result_manual.csv',
        'csv_fn': 'DW_ESRI_Annual_LULC_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\DW_ESRI_Annual_LULC_mut_mapping_result_com.csv',
        'csv_fn': 'DW_ESRI_Annual_LULC_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\DW_ESRI_Annual_LULC_mut_mapping_result_sas.csv',
        'csv_fn': 'DW_ESRI_Annual_LULC_mut_mapping_result_sas.csv'}},
        'DW_FNF4': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\DW_FNF4_mut_mapping_result_manual.csv',
        'csv_fn': 'DW_FNF4_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\DW_FNF4_mut_mapping_result_com.csv',
        'csv_fn': 'DW_FNF4_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\DW_FNF4_mut_mapping_result_sas.csv',
        'csv_fn': 'DW_FNF4_mut_mapping_result_sas.csv'}},
        'DW_GISD30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\DW_GISD30_mut_mapping_result_manual.csv',
        'csv_fn': 'DW_GISD30_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\DW_GISD30_mut_mapping_result_com.csv',
        'csv_fn': 'DW_GISD30_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\DW_GISD30_mut_mapping_result_sas.csv',
        'csv_fn': 'DW_GISD30_mut_mapping_result_sas.csv'}},
        'DW_GL30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\DW_GL30_mut_mapping_result_manual.csv',
        'csv_fn': 'DW_GL30_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\DW_GL30_mut_mapping_result_com.csv',
        'csv_fn': 'DW_GL30_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\DW_GL30_mut_mapping_result_sas.csv',
        'csv_fn': 'DW_GL30_mut_mapping_result_sas.csv'}},
        'DW_GLC_FCS30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\DW_GLC_FCS30_mut_mapping_result_manual.csv',
        'csv_fn': 'DW_GLC_FCS30_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\DW_GLC_FCS30_mut_mapping_result_com.csv',
        'csv_fn': 'DW_GLC_FCS30_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\DW_GLC_FCS30_mut_mapping_result_sas.csv',
        'csv_fn': 'DW_GLC_FCS30_mut_mapping_result_sas.csv'}},
        'DW_GSW': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\DW_GSW_mut_mapping_result_manual.csv',
        'csv_fn': 'DW_GSW_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\DW_GSW_mut_mapping_result_com.csv',
        'csv_fn': 'DW_GSW_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\DW_GSW_mut_mapping_result_sas.csv',
        'csv_fn': 'DW_GSW_mut_mapping_result_sas.csv'}},
        'DW_WSF': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\DW_WSF_mut_mapping_result_manual.csv',
        'csv_fn': 'DW_WSF_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\DW_WSF_mut_mapping_result_com.csv',
        'csv_fn': 'DW_WSF_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\DW_WSF_mut_mapping_result_sas.csv',
        'csv_fn': 'DW_WSF_mut_mapping_result_sas.csv'}},
        'ESRI_Annual_LULC_FNF4': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\ESRI_Annual_LULC_FNF4_mut_mapping_result_manual.csv',
        'csv_fn': 'ESRI_Annual_LULC_FNF4_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\ESRI_Annual_LULC_FNF4_mut_mapping_result_com.csv',
        'csv_fn': 'ESRI_Annual_LULC_FNF4_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\ESRI_Annual_LULC_FNF4_mut_mapping_result_sas.csv',
        'csv_fn': 'ESRI_Annual_LULC_FNF4_mut_mapping_result_sas.csv'}},
        'ESRI_Annual_LULC_GISD30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\ESRI_Annual_LULC_GISD30_mut_mapping_result_manual.csv',
        'csv_fn': 'ESRI_Annual_LULC_GISD30_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\ESRI_Annual_LULC_GISD30_mut_mapping_result_com.csv',
        'csv_fn': 'ESRI_Annual_LULC_GISD30_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\ESRI_Annual_LULC_GISD30_mut_mapping_result_sas.csv',
        'csv_fn': 'ESRI_Annual_LULC_GISD30_mut_mapping_result_sas.csv'}},
        'ESRI_Annual_LULC_GL30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\ESRI_Annual_LULC_GL30_mut_mapping_result_manual.csv',
        'csv_fn': 'ESRI_Annual_LULC_GL30_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\ESRI_Annual_LULC_GL30_mut_mapping_result_com.csv',
        'csv_fn': 'ESRI_Annual_LULC_GL30_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\ESRI_Annual_LULC_GL30_mut_mapping_result_sas.csv',
        'csv_fn': 'ESRI_Annual_LULC_GL30_mut_mapping_result_sas.csv'}},
        'ESRI_Annual_LULC_GLC_FCS30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\ESRI_Annual_LULC_GLC_FCS30_mut_mapping_result_manual.csv',
        'csv_fn': 'ESRI_Annual_LULC_GLC_FCS30_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\ESRI_Annual_LULC_GLC_FCS30_mut_mapping_result_com.csv',
        'csv_fn': 'ESRI_Annual_LULC_GLC_FCS30_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\ESRI_Annual_LULC_GLC_FCS30_mut_mapping_result_sas.csv',
        'csv_fn': 'ESRI_Annual_LULC_GLC_FCS30_mut_mapping_result_sas.csv'}},
        'ESRI_Annual_LULC_GSW': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\ESRI_Annual_LULC_GSW_mut_mapping_result_manual.csv',
        'csv_fn': 'ESRI_Annual_LULC_GSW_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\ESRI_Annual_LULC_GSW_mut_mapping_result_com.csv',
        'csv_fn': 'ESRI_Annual_LULC_GSW_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\ESRI_Annual_LULC_GSW_mut_mapping_result_sas.csv',
        'csv_fn': 'ESRI_Annual_LULC_GSW_mut_mapping_result_sas.csv'}},
        'ESRI_Annual_LULC_WSF': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\ESRI_Annual_LULC_WSF_mut_mapping_result_manual.csv',
        'csv_fn': 'ESRI_Annual_LULC_WSF_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\ESRI_Annual_LULC_WSF_mut_mapping_result_com.csv',
        'csv_fn': 'ESRI_Annual_LULC_WSF_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\ESRI_Annual_LULC_WSF_mut_mapping_result_sas.csv',
        'csv_fn': 'ESRI_Annual_LULC_WSF_mut_mapping_result_sas.csv'}},
        'FNF4_GISD30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\FNF4_GISD30_mut_mapping_result_manual.csv',
        'csv_fn': 'FNF4_GISD30_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\FNF4_GISD30_mut_mapping_result_com.csv',
        'csv_fn': 'FNF4_GISD30_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\FNF4_GISD30_mut_mapping_result_sas.csv',
        'csv_fn': 'FNF4_GISD30_mut_mapping_result_sas.csv'}},
        'FNF4_GL30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\FNF4_GL30_mut_mapping_result_manual.csv',
        'csv_fn': 'FNF4_GL30_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\FNF4_GL30_mut_mapping_result_com.csv',
        'csv_fn': 'FNF4_GL30_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\FNF4_GL30_mut_mapping_result_sas.csv',
        'csv_fn': 'FNF4_GL30_mut_mapping_result_sas.csv'}},
        'FNF4_GLC_FCS30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\FNF4_GLC_FCS30_mut_mapping_result_manual.csv',
        'csv_fn': 'FNF4_GLC_FCS30_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\FNF4_GLC_FCS30_mut_mapping_result_com.csv',
        'csv_fn': 'FNF4_GLC_FCS30_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\FNF4_GLC_FCS30_mut_mapping_result_sas.csv',
        'csv_fn': 'FNF4_GLC_FCS30_mut_mapping_result_sas.csv'}},
        'FNF4_GSW': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\FNF4_GSW_mut_mapping_result_manual.csv',
        'csv_fn': 'FNF4_GSW_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\FNF4_GSW_mut_mapping_result_com.csv',
        'csv_fn': 'FNF4_GSW_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\FNF4_GSW_mut_mapping_result_sas.csv',
        'csv_fn': 'FNF4_GSW_mut_mapping_result_sas.csv'}},
        'FNF4_WSF': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\FNF4_WSF_mut_mapping_result_manual.csv',
        'csv_fn': 'FNF4_WSF_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\FNF4_WSF_mut_mapping_result_com.csv',
        'csv_fn': 'FNF4_WSF_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\FNF4_WSF_mut_mapping_result_sas.csv',
        'csv_fn': 'FNF4_WSF_mut_mapping_result_sas.csv'}},
        'GISD30_GL30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GISD30_GL30_mut_mapping_result_manual.csv',
        'csv_fn': 'GISD30_GL30_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GISD30_GL30_mut_mapping_result_com.csv',
        'csv_fn': 'GISD30_GL30_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GISD30_GL30_mut_mapping_result_sas.csv',
        'csv_fn': 'GISD30_GL30_mut_mapping_result_sas.csv'}},
        'GISD30_GLC_FCS30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GISD30_GLC_FCS30_mut_mapping_result_manual.csv',
        'csv_fn': 'GISD30_GLC_FCS30_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GISD30_GLC_FCS30_mut_mapping_result_com.csv',
        'csv_fn': 'GISD30_GLC_FCS30_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GISD30_GLC_FCS30_mut_mapping_result_sas.csv',
        'csv_fn': 'GISD30_GLC_FCS30_mut_mapping_result_sas.csv'}},
        'GISD30_GSW': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GISD30_GSW_mut_mapping_result_manual.csv',
        'csv_fn': 'GISD30_GSW_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GISD30_GSW_mut_mapping_result_com.csv',
        'csv_fn': 'GISD30_GSW_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GISD30_GSW_mut_mapping_result_sas.csv',
        'csv_fn': 'GISD30_GSW_mut_mapping_result_sas.csv'}},
        'GISD30_WSF': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GISD30_WSF_mut_mapping_result_manual.csv',
        'csv_fn': 'GISD30_WSF_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GISD30_WSF_mut_mapping_result_com.csv',
        'csv_fn': 'GISD30_WSF_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GISD30_WSF_mut_mapping_result_sas.csv',
        'csv_fn': 'GISD30_WSF_mut_mapping_result_sas.csv'}},
        'GL30_GLC_FCS30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GL30_GLC_FCS30_mut_mapping_result_manual.csv',
        'csv_fn': 'GL30_GLC_FCS30_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GL30_GLC_FCS30_mut_mapping_result_com.csv',
        'csv_fn': 'GL30_GLC_FCS30_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GL30_GLC_FCS30_mut_mapping_result_sas.csv',
        'csv_fn': 'GL30_GLC_FCS30_mut_mapping_result_sas.csv'}},
        'GL30_GSW': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GL30_GSW_mut_mapping_result_manual.csv',
        'csv_fn': 'GL30_GSW_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GL30_GSW_mut_mapping_result_com.csv',
        'csv_fn': 'GL30_GSW_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GL30_GSW_mut_mapping_result_sas.csv',
        'csv_fn': 'GL30_GSW_mut_mapping_result_sas.csv'}},
        'GL30_WSF': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GL30_WSF_mut_mapping_result_manual.csv',
        'csv_fn': 'GL30_WSF_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GL30_WSF_mut_mapping_result_com.csv',
        'csv_fn': 'GL30_WSF_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GL30_WSF_mut_mapping_result_sas.csv',
        'csv_fn': 'GL30_WSF_mut_mapping_result_sas.csv'}},
        'GLC_FCS30_GSW': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GLC_FCS30_GSW_mut_mapping_result_manual.csv',
        'csv_fn': 'GLC_FCS30_GSW_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GLC_FCS30_GSW_mut_mapping_result_com.csv',
        'csv_fn': 'GLC_FCS30_GSW_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GLC_FCS30_GSW_mut_mapping_result_sas.csv',
        'csv_fn': 'GLC_FCS30_GSW_mut_mapping_result_sas.csv'}},
        'GLC_FCS30_WSF': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GLC_FCS30_WSF_mut_mapping_result_manual.csv',
        'csv_fn': 'GLC_FCS30_WSF_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GLC_FCS30_WSF_mut_mapping_result_com.csv',
        'csv_fn': 'GLC_FCS30_WSF_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GLC_FCS30_WSF_mut_mapping_result_sas.csv',
        'csv_fn': 'GLC_FCS30_WSF_mut_mapping_result_sas.csv'}},
        'GSW_WSF': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GSW_WSF_mut_mapping_result_manual.csv',
        'csv_fn': 'GSW_WSF_mut_mapping_result_manual.csv'},
        'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GSW_WSF_mut_mapping_result_com.csv',
        'csv_fn': 'GSW_WSF_mut_mapping_result_com.csv'},
        'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GSW_WSF_mut_mapping_result_sas.csv',
        'csv_fn': 'GSW_WSF_mut_mapping_result_sas.csv'}}}
    
    # 设置权重
    weights = {
        Manual_Method: 0.4,  # manual
        Semantic_Method: 0.3,  # semantic similarity
        Cooccurence_Method: 0.3  # co-occurrence matrix
    }
    save_dir = r"./result/ensemble_result"
    batch_candidate_matching_set_creation_btw_two_map(primary_match_infos_maps, weights,save_dir)