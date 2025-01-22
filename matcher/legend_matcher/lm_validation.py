import pandas as pd
import networkx as nx
import json
from sklearn.metrics import accuracy_score, confusion_matrix, classification_report

# generate global class mapping based on the matches file
def generate_global_class_mapping(csv_file):
    # 读取CSV文件
    df = pd.read_csv(csv_file)
    
    # 初始化全局类别映射表
    global_class_mapping = {}
    global_class_counter = 1
    
    # 遍历每一行
    for _, row in df.iterrows():
        # 提取非空值并生成类别列表
        class_list = sorted([
            f"{key}_{int(row[key])}"
            for key in row.index  # 忽略最后一列（Score）
            if '_Class_Code' in key and pd.notna(row[key])
        ])
        
        # 检查当前类别列表是否已存在
        exists = False
        for _, existing_class_list in global_class_mapping.items():
            if set(class_list) == set(existing_class_list):
                exists = True
                break
        
        # 如果不存在，则新增一个全局类别
        if not exists:
            global_class_mapping[f"Global_Class_{global_class_counter}"] = class_list
            global_class_counter += 1
    
    return global_class_mapping

# map sample class to global class
def map_to_global_class(row, global_mapping):
    # 提取点的类别组合
    point_classes = [
        f"{col}_{int(row[col])}" for col in row.index if "_Class_Code" in col and pd.notna(row[col]) and row[col] != '*'
    ]
    #print(point_classes)
    
    # 遍历全局类别映射表，找到最符合的全局类别
    matched_global_class = None
    for global_class, class_list in global_mapping.items():
        # 如果点的类别组合是全局类别的子集或完全匹配
        if set(class_list).issubset(set(point_classes)) or set(point_classes).issubset(set(class_list)):
            matched_global_class = global_class  # 子集匹配，暂存
            # 优先匹配最具体的（即类别列表完全匹配）
            if set(point_classes) == set(class_list):
                break
    if matched_global_class is not None: print(f"Find matched global class for point {point_classes}: {global_mapping[matched_global_class]}")    
    return matched_global_class  # 返回最具体的匹配或 None

    
def overall_agreement(sample_csv_path, lm_csv_path):
    # Step 1: load matches and set global class code
    global_class_mapping = generate_global_class_mapping(lm_csv_path)
    print("Global Class Mapping:\n", global_class_mapping)
    # Step 2: load samples and set matches' global class code
    validation_data = pd.read_csv(sample_csv_path)
    validation_data['Mapped_Global_Class'] = validation_data.apply(
        map_to_global_class, axis=1, global_mapping=global_class_mapping
    )
    #print(validation_data['Mapped_Global_Class'].unique())
    # Step 3: validate
    total, disagree_count = validation_data.shape[0], validation_data['Mapped_Global_Class'].isna().sum()
    print(f"Number of samples: {validation_data.shape[0]}\nNubmer of Agreement Points: {total-disagree_count}\nOverall Agreement: {(total-disagree_count)/total :.2%}")

if __name__ == '__main__':
    sample_csv_path = r'C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCAP\matcher\legend_matcher\result\samples\sample_final.csv'
    lm_manual_csv_path = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCAP\matcher\legend_matcher\result\integrate_result\eight_maps_mapping_result_manual.csv"
    lm_sas_csv_path = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCAP\matcher\legend_matcher\result\integrate_result\eight_maps_mapping_result_sas.csv"
    lm_cm_csv_path = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCAP\matcher\legend_matcher\result\integrate_result\eight_maps_mapping_result_cm.csv"
    overall_agreement(sample_csv_path, lm_manual_csv_path)