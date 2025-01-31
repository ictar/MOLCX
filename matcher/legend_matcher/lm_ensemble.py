import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
import pandas as pd
import numpy as np

from pathlib import Path
from utils.path import make_sure_dir_exist

import lm_config as lmcfg


# Step 0: load mapping result
def load_mapping_result(csv_path):
    df = pd.read_csv(csv_path)
    score_columns = [ele for ele in df.columns.tolist() if "score" in ele.lower()]
    df[score_columns] = df[score_columns].fillna(0)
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
def generate_final_table(final_matches, threshold=0.5):
    # 标记置信度不足的匹配
    final_matches["Review_Needed"] = final_matches["Total_Score"] < threshold
    return final_matches

def candidate_matching_set_creation_btw_two_map(primary_match_infos, weights, save_dir, save_prefix):
    make_sure_dir_exist(save_dir)
    matches = {}
    for match_method, info in primary_match_infos.items():
        if match_method == lmcfg.Ensemble_Method: continue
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
    final_table.to_csv(os.path.join(save_dir, f"{save_prefix}_mapping_result_ensemble.csv"), index=False)
    conflict_matches.to_csv(os.path.join(save_dir, f"{save_prefix}_mapping_result_ensemble_conflict.csv"), index=False)
    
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
    batch_candidate_matching_set_creation_btw_two_map(lmcfg.Primary_Match_Infos, lmcfg.Ensemble_Weights,lmcfg.Ensemble_Result_Dir)