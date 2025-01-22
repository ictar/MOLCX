import os
import pandas as pd
import networkx as nx

def load_pairwise_matches(match_file_paths):
    pairwise_matches = []

    # 读取所有匹配文件
    for file_path in match_file_paths:
        df = pd.read_csv(file_path)
        pairwise_matches.append(df)
    print(f"{len(match_file_paths)} files are loaded.")
    return pairwise_matches
   
# 计算分量总权重
def calculate_component_weight(component, graph):
    total_weight = 0
    for u, v in graph.subgraph(component).edges:
        total_weight += graph[u][v]['weight']
    return total_weight 

def show_graph_components(components):
    for i, component in enumerate(components):
        print(f"Component {i + 1}: {component}")
    
def strict_mode(match_file_paths, score_threshold = 0.5, save_to=None):
    """Infer global legend match among N maps.

    Args:
        match_file_paths (list): list of match pair file path
    """   
    # load data 
    pairwise_matches = load_pairwise_matches(match_file_paths)
        
    # 创建一个无向图
    G = nx.Graph()

    # 遍历所有两两匹配文件，添加边到图中
    for df in pairwise_matches:
        columns = df.columns.to_list()
        score_columns = [ele for ele in columns if "score" in ele.lower()]
        df['Score'] = df[score_columns].mean(axis=1)
        map_1_Class_Code, map_2_Class_Code = (ele for ele in columns if "Class_Code" in ele)
        map_1_name, map_2_name = map_1_Class_Code.split('_Class_Code')[0], map_2_Class_Code.split('_Class_Code')[0]
        print(f"Handle {map_1_name} and {map_2_name}")
        for _, row in df.iterrows():
            map_1_class = f"{map_1_name}_{row[map_1_Class_Code]}"
            map_2_class = f"{map_2_name}_{row[map_2_Class_Code]}"
            
            score = row['Score']
            label_1 = row[f"{map_1_name}_Label"]
            label_2 = row[f"{map_2_name}_Label"]
            
            # 只添加高置信度的边
            if score >= score_threshold:
                if G.has_edge(map_1_class, map_2_class):
                    # 如果边已存在，保留最高权重
                    G[map_1_class][map_2_class]['weight'] = max(G[map_1_class][map_2_class]['weight'], score)
                else:
                    # 添加新边，存储权重和标签信息
                    G.add_edge(map_1_class, map_2_class, weight=score)
                
                # 设置节点属性
                G.nodes[map_1_class]['label'] = label_1
                G.nodes[map_2_class]['label'] = label_2
         
    #save the graph
    if save_to: nx.write_gexf(G, save_to.replace('csv', 'gexf'))
    # 获取所有连通分量
    connected_components = list(nx.connected_components(G))
    print("=====> Show all connected components <=====")
    show_graph_components(connected_components)
    
    # 按总权重排序连通分量（优先规则）
    connected_components.sort(key=lambda comp: calculate_component_weight(comp, G), reverse=True)
    
    # 记录每个类别所属的连通分量
    class_to_component = {}
    final_components = []
    
    # 类别冲突处理：如果一个类别在多个连通分量中出现，可以通过冲突解决策略（如最高 Score）将其归入最优匹配。
    for component in connected_components:
        is_conflicted = False
        for node in component:
            if node in class_to_component:
                # 冲突类别，按优先规则忽略当前分量
                is_conflicted = True
                print("[CONFLICTED!!!]", component)
                break
        if not is_conflicted:
            # 添加分量到最终结果
            final_components.append(component)
            # 更新类别所属分量记录
            for node in component:
                class_to_component[node] = component
         
    print("=====> Show all final components <=====")
    show_graph_components(connected_components)
           
    # 整理连通分量为 DataFrame 格式
    output_rows = []

    for component in final_components:
        # 创建一个字典存储当前连通分量的匹配
        match_row = {}
        for node in component:
            parts = node.split('_')
            map_name, class_code = '_'.join(parts[:-1]), parts[-1]
            label = G.nodes[node]['label']
            # 按地图名称存储类别和标签
            match_row[f"{map_name}_Class_Code"] = class_code
            match_row[f"{map_name}_Label"] = label
        # 添加匹配结果到输出列表
        output_rows.append(match_row)

    # 转换为 DataFrame
    final_matches_df = pd.DataFrame(output_rows)

    # 按列名排序（确保地图顺序一致）
    sorted_columns = sorted(final_matches_df.columns, key=lambda x: (x.split('_')[0], x.split('_')[1]))
    final_matches_df = final_matches_df[sorted_columns]

    if save_to: final_matches_df.to_csv(save_to, index=False)
    return final_matches_df
            
    
def median_strict_mode(match_infos, save_to): pass

def loose_mode(match_infos, save_to): pass

import lm_config as lmcfg
if __name__ == '__main__':
    # ss
    #match_file_paths = [ val[lmcfg.Semantic_Method]['csv_path'] for val in lmcfg.Primary_Match_Infos.values()]
    #save_to = os.path.join(lmcfg.Integration_Result_Dir, 'eight_maps_mapping_result_sas.csv')
    # cm
    match_file_paths = [ val[lmcfg.Cooccurence_Method]['csv_path'] for val in lmcfg.Primary_Match_Infos.values()]
    save_to = os.path.join(lmcfg.Integration_Result_Dir, 'eight_maps_mapping_result_cm.csv')
    strict_mode(match_file_paths, save_to=save_to)