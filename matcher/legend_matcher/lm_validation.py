import numpy as np
import pandas as pd
import networkx as nx
import json, os
from pathlib import Path
from sklearn.metrics import accuracy_score, confusion_matrix, classification_report

import lm_config as lmcfg

############### [BEGIN] Common Methds ###############
# map sample class to global class (with rule) (for more than one map matches)
def match_matches_to_unified_classes(sample_row, legend_matches, land_cover_column_name):
    class_code_columns = [col for col in sample_row.index if col in legend_matches.columns and "_Class_Code" in col and pd.notna(sample_row[col]) and sample_row[col] != '*']
    # 提取点的类别组合
    sample_values  = sample_row[class_code_columns].dropna().values
    #print(point_classes)
    
    # 遍历全局类别映射表，找到最符合的全局类别
    for _, legend_row in legend_matches.iterrows():
        legend_values = legend_row[class_code_columns].dropna().values
        # 完全匹配
        if set(sample_values) == set(legend_values):
            return legend_row[land_cover_column_name], "Full Match"
        
        # 子集匹配
        if set(sample_values).issubset(set(legend_values)) or set(legend_values).issubset(set(sample_values)):
            return legend_row[land_cover_column_name], "Subset Match"
                
    # 无匹配
    return None, "No Match"

# 映射样本点到统一分类(for single map match)
# TOFIX: one class code of to-validated map may map to multiple unified classes, in this case, we set the unified classes to those 
def match_single_map_to_unified_classes(map_name, sample_points, map_legend, land_cover_column_name):
    mapping = dict(zip(map_legend[f"{map_name}_Class_Code"], map_legend[land_cover_column_name]))
    unified_classes = sample_points[f"{map_name}_Class_Code"].map(mapping)
    return unified_classes
    
# calculate confusion matrix, OA, PA and UA
def calculate_metrics(y_true, y_pred, label_mapping): 
    """
    Calculate confusion matrix, PA, UA, and OA with aligned labels.
    Use class labels instead of class codes.
    """
    if y_true.empty or y_pred.empty:
        return {
            "Confusion Matrix": None,
            "Labels": [],  # 使用 class label
            "Producer's Accuracy": 0,
            "User's Accuracy": 0,
            "Overall Accuracy": 0,
        }
    y_true = y_true.astype('int')
    y_pred = y_pred.astype('int')
    # 将 class code 转换为 class label
    y_true_labels = y_true.map(label_mapping)
    y_pred_labels = y_pred.map(label_mapping)
    #print("Label mapping:", label_mapping, "unique y_true_labels:", set(y_true_labels),y_true.unique(), "; unique y_pred_labels:", set(y_pred_labels), y_pred.unique())
    # 获取所有唯一标签的并集
    all_labels = sorted(set(y_true_labels).union(set(y_pred_labels))) 
    print("All labels:", all_labels)

    # 计算混淆矩阵
    cm = confusion_matrix(y_true_labels, y_pred_labels, labels=all_labels)

    # 计算生产者精度 (PA) 和用户精度 (UA)
    cm_sum = cm.sum(axis=1, keepdims=True)  # 每一行的总数（实际值）
    PA = np.diag(cm) / cm_sum.flatten()  # 生产者精度
    UA = np.diag(cm) / cm.sum(axis=0)  # 用户精度
    PA = np.nan_to_num(PA, nan=0.0)  # 替换 NaN 为 0（防止除以 0）
    UA = np.nan_to_num(UA, nan=0.0)

    # 计算总体精度 (OA)
    OA = np.trace(cm) / cm.sum()

    return {
        "Confusion Matrix": cm,
        "Labels": all_labels,  # 使用 class label
        "Producer's Accuracy": PA,
        "User's Accuracy": UA,
        "Overall Accuracy": OA
    }

# 去除 NaN 样本点的函数
def remove_nan_samples(sample_points, column_name):
    """
    Remove rows with NaN values in the specified column.
    """
    return sample_points.dropna(subset=[column_name])

def save_results_to_excel(results, output_path):
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        # 计数器，确保至少有一个工作表
        sheet_written = False
        
        # 初始化 Overview 数据列表
        overview_data = []
        
        for map_name, metrics in results.items():
            try:
                # 混淆矩阵数据
                cm = metrics["Confusion Matrix"]
                labels = metrics["Labels"]
                pa = metrics["Producer's Accuracy"]
                ua = metrics["User's Accuracy"]
                oa = metrics["Overall Accuracy"]
                sample_count = metrics.get("Sample Count", np.sum(cm)) if cm is not None else metrics.get("Sample Count", 0)

                
                # 将混淆矩阵扩展为包含 PA 和 UA 的 DataFrame
                if cm is not None and len(cm) != 0:
                    cm_df = pd.DataFrame(
                        cm,
                        index=[f"True_{label}" for label in labels],
                        columns=[f"Pred_{label}" for label in labels]
                    )
                    # 添加生产者精度 (PA) 作为新列
                    cm_df["Producer's Accuracy (PA)"] = pa
                    # 添加用户精度 (UA) 作为新行
                    ua_row = list(ua) + [np.nan] # UA 行，最后一个位置为 NaN
                    cm_df.loc["User's Accuracy (UA)"] = ua_row
                    # 添加总体精度 (OA)
                    cm_df.loc["Overall Accuracy (OA)"] = [np.nan] * (len(labels)) + [oa]
                else:
                    cm = []
                    labels = []
                    pa = []
                    ua = []
                    cm_df = pd.DataFrame({"Message": ["No confusion matrix available"]})
                    
                cm_df.to_excel(writer, sheet_name=f"{map_name}_CM")
                sheet_written = True

                # indices 保存
                indexes = {"Overall Accuracy (OA)": metrics["Overall Accuracy"]}
                # extra information
                extra_info = metrics.get('extra', {})
                if extra_info: indexes.update(extra_info)
            
                idx_df = pd.DataFrame(indexes.items(), columns=('index', 'value'))
                # 如果精度表非空，写入工作表
                if not idx_df.empty:
                    idx_df.to_excel(writer, sheet_name=f"{map_name}_Metrics")
                    sheet_written = True
                    
                # 汇总 Overview 数据
                label_pa_ua = [
                    f"PA={pa_val:.2f}, UA={ua_val:.2f}" for pa_val, ua_val in zip(pa, ua)
                ] if labels else ["No data"] * len(labels)
                overview_row = [map_name] + label_pa_ua + [f"Samples={sample_count}", f"OA={oa:.2f}"]
                overview_data.append(overview_row)
                
            except Exception as e:
                print(f"[{map_name}] Exception: {e} with data: {metrics}")
                raise e

        #print(f"Overview data:\n", overview_data)
        # 创建 Overview 表格
        if overview_data:
            # 列名：地图名 + 每个类别的 PA 和 UA + 样本数和总体精度
            max_labels = max(len(row) - 2 for row in overview_data)  # 找到最大类别数
            overview_columns = ["Map Name"] + [
                f"Class {i + 1}" for i in range(max_labels)
            ] + ["Sample Count", "Overall Accuracy"]
            # 填充缺失值
            for row in overview_data:
                while len(row) < len(overview_columns):
                    row.insert(-2, "No data")
            overview_df = pd.DataFrame(overview_data, columns=overview_columns)
            overview_df.to_excel(writer, sheet_name="Overview", index=False)
            sheet_written = True
            
        print("Is sheet written?", sheet_written)
        # 如果没有任何工作表被写入，创建一个空的默认工作表
        if not sheet_written:
            pd.DataFrame({"Message": ["No data available"]}).to_excel(writer, sheet_name="Empty")
    
    print(f"Results saved to {output_path}")

############### [END] Common Methds ###############

def evaluate_legend_matches(sample_csv_path, lm_csv_path, land_cover_column_name="land_cover"):
    # load data
    sample_points = pd.read_csv(sample_csv_path)
    legend_matches = pd.read_csv(lm_csv_path)
    # TODO match predicted class of sample to MOLCA legend
    samples = []
    for _, sample_row in sample_points.iterrows():
        unified_class, match_type = match_matches_to_unified_classes(sample_row, legend_matches, land_cover_column_name)
        if unified_class: # only verify those matches
            samples.append({
                "Point ID": sample_row["cat"],
                land_cover_column_name: sample_row[land_cover_column_name],
                f"Predicted_{land_cover_column_name}": unified_class,
                "Match Type": match_type
            })

    samples_df = pd.DataFrame(samples, columns=["Point ID", land_cover_column_name, f"Predicted_{land_cover_column_name}", "Match Type"])
    # remove NaN points
    samples_df = remove_nan_samples(samples_df, f"Predicted_{land_cover_column_name}")
    # calculate the indexes
    y_true = samples_df[land_cover_column_name]
    y_pred = samples_df[f"Predicted_{land_cover_column_name}"]
    metrics = calculate_metrics(y_true, y_pred, lmcfg.MOLCA_Label_Mapping)
    total_points = len(samples_df)
    full_match_count = len(samples_df[samples_df["Match Type"] == "Full Match"])
    subset_match_count = len(samples_df[samples_df["Match Type"] == "Subset Match"])
    no_match_count = len(samples_df[samples_df["Match Type"] == "No Match"])

    consistency_count = len(samples_df[samples_df[land_cover_column_name] == samples_df[f"Predicted_{land_cover_column_name}"]])
    
    metrics['extra'] = {
        "Total Sample Count": total_points,
        "Labels Involved": ",".join(str(ele) for ele in legend_matches[land_cover_column_name].unique().tolist()),
        "Number of Matches": full_match_count + subset_match_count,
        "Full Match Count": full_match_count,
        "Full Match Ratio": full_match_count / total_points if total_points else 0,
        "Subset Match Count": subset_match_count,
        "Subset Match Ratio": subset_match_count / total_points  if total_points else 0,
        "No Match Count": no_match_count,
        "No Match Ratio": no_match_count / total_points  if total_points else 0,
        "Consistency Count": consistency_count,
        "Consistency Ratio": consistency_count / total_points  if total_points else 0,
    }

    # show
    print(f"""Results:\n{samples_df}\n\nMetrics: {metrics}""")
    return metrics


# evaluate matches between two maps 
def evaludate_between_two_maps(sample_csv_path, match_infos, land_cover_column_name, save_to):
    results = {}
    for pair_name, lm_csv_path in match_infos.items():
        print(f"Begin to evaluate {pair_name} using {Path(lm_csv_path).stem}")
        metrics = evaluate_legend_matches(sample_csv_path, lm_csv_path, land_cover_column_name)
        results[pair_name] = metrics
            
    # save result
    save_results_to_excel(results, save_to)


def evaluate_one_map(sample_csv_path, match_infos_dir, land_cover_column_name, save_to):
    # list all map information
    map_legends = {}
    for fn in os.listdir(match_infos_dir):
        fp = os.path.join(match_infos_dir, fn)
        if os.path.isfile(fp) and Path(fp).name.endswith('.csv') and '_MOLCA' in Path(fp).name:
            map_name = Path(fp).name.split('_MOLCA')[0]
            df = pd.read_csv(fp)
            df[f"{map_name}_Class_Code"] = df[f"{map_name}_Class_Code"].astype('int')
            map_legends[map_name] = df
    print(f"There are {len(map_legends)} maps to evaluate")
    
    sample_points = pd.read_csv(sample_csv_path)
    results = {}
    for map_name in map_legends.keys():
        print(f"Begin to evaludate {map_name}")
        # 映射到统一分类
        sample_points[f"{map_name}_{land_cover_column_name}"] = match_single_map_to_unified_classes(map_name, sample_points, map_legends[map_name], land_cover_column_name)
        # 去除 NaN 样本点
        filtered_points = remove_nan_samples(sample_points, f"{map_name}_{land_cover_column_name}")

        y_true = filtered_points[land_cover_column_name]
        y_pred = filtered_points[f"{map_name}_{land_cover_column_name}"]

        metrics = calculate_metrics(y_true, y_pred, lmcfg.MOLCA_Label_Mapping)
        results[map_name] = metrics
        
    # save result
    save_results_to_excel(results, save_to)


def main_evaluate_one_map(sample_csv_path):
    match_infos_dir = r"/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/Processing_and_data_descriptions/Legend_matching/ensemble_method/map2MOLCA"
    save_to = os.path.join(lmcfg.Validation_Result_Dir, f"evaluation_one_map.xlsx")
    land_cover_column_name="land_cover"
    evaluate_one_map(sample_csv_path, match_infos_dir, land_cover_column_name, save_to)
    
def main_evaluate_two_maps(sample_csv_path, method):
     match_infos = {pair_name: info[method]['csv_path'] for pair_name, info in lmcfg.Primary_Match_Infos.items()}
     save_to = os.path.join(lmcfg.Validation_Result_Dir, f"evaluation_two_maps_{method}.xlsx")
     land_cover_column_name="land_cover"
     
     evaludate_between_two_maps(sample_csv_path, match_infos, land_cover_column_name, save_to)
    
def main_evaludate_eight_maps(sample_csv_path):
    lm_csv_infos = {
        'manual': r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCAP\matcher\legend_matcher\result\integrate_result\eight_maps_mapping_result_manual.csv",
        "sas": r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCAP\matcher\legend_matcher\result\integrate_result\eight_maps_mapping_result_sas.csv",
        "cm":  r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCAP\matcher\legend_matcher\result\integrate_result\eight_maps_mapping_result_cm.csv"
    }

    for method, lm_csv_path in lm_csv_infos.items():
        print(f"Evaludate legend matches using {method} method")
        evaluate_legend_matches(sample_csv_path, lm_csv_path)
        
if __name__ == '__main__':
    sample_csv_path = r'C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCAP\matcher\legend_matcher\result\samples\sample_final.csv'
    #sample_csv_path = r"/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCAP/matcher/legend_matcher/result/samples/sample_final.csv"
    #main_evaluate_one_map(sample_csv_path)
    main_evaluate_two_maps(sample_csv_path, lmcfg.Manual_Method)
    main_evaluate_two_maps(sample_csv_path, lmcfg.Semantic_Method)
    main_evaluate_two_maps(sample_csv_path, lmcfg.Cooccurence_Method)
    #main_evaluate_two_maps(sample_csv_path, lmcfg.Ensemble_Method)