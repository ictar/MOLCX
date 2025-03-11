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

def show_graph_components(graph, components):
    for i, component in enumerate(components):
        print(f"Component {i + 1}: {component}. Weight: {calculate_component_weight(component, graph)}. Is it a complete graph? {is_fully_connected(component, graph)}")
    
def is_fully_connected(component, graph):
    subgraph = graph.subgraph(component)
    n = len(component)
    for node in subgraph.nodes:
        if subgraph.degree[node] != n - 1:  # 完全连通图的度数为 n-1
            return False
    return True

# 拆分非完全连通分量
def split_into_subcomponents(graph, node_groups):
    """
    将图的连通分量拆分为满足条件的子连通分量，且保证输出稳定。
    
    参数：
    - graph: NetworkX 图对象。
    - node_groups: dict，节点到组的映射，例如 {1: 'A', 2: 'A', 3: 'B', 4: 'C'}。
    
    返回：
    - subcomponents: list，每个元素是一个子连通分量的节点集合。
    """
    subcomponents = []
    visited_nodes = set()  # 用于记录已访问的节点
    edges = sorted(graph.edges())  # 对边按节点编号排序，保证稳定性

    # 遍历每条边
    for u, v in edges:
        if u in visited_nodes and v in visited_nodes:
            continue  # 跳过已经处理过的节点

        # 创建一个初始子连通分量
        current_subcomponent = {u, v}
        visited_nodes.add(u)
        visited_nodes.add(v)
        visited_groups = {node_groups[u], node_groups[v]}

        # 尝试扩展子连通分量，确保节点来自不同组
        queue = sorted(current_subcomponent)  # 使用队列进行广度优先搜索
        while queue:
            node = queue.pop(0)
            for neighbor in sorted(graph.neighbors(node)):  # 按升序扩展邻居
                if (
                    neighbor not in current_subcomponent
                    and node_groups[neighbor] not in visited_groups
                ):
                    current_subcomponent.add(neighbor)
                    visited_nodes.add(neighbor)
                    visited_groups.add(node_groups[neighbor])
                    queue.append(neighbor)

        # 添加当前子连通分量
        subcomponents.append(current_subcomponent)

    return subcomponents

def integration_N_matches(match_file_paths, score_threshold = 0.5, save_to=None):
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
    
    # set map name for each node
    node_groups = {}
    for node in G.nodes:
        parts = node.split('_')
        map_name, class_code = '_'.join(parts[:-1]), parts[-1]
        node_groups[node] = map_name
        
    # 获取所有连通分量
    connected_components = list(nx.connected_components(G))
    print("=====> Show all connected components <=====")
    show_graph_components(G, connected_components)
    
    # 按总权重排序连通分量（优先规则）
    connected_components.sort(key=lambda comp: calculate_component_weight(comp, G), reverse=True)
    
    # 记录每个类别所属的连通分量
    class_to_component = {}
    final_components = []
    
    for component in connected_components:
        if is_fully_connected(component, G):
            # 如果完全连通，直接加入
            final_components.append({"nodes": component, "status": "Completed"})
        else:
            # 如果非完全连通，使用新的拆分逻辑
            subgraph = G.subgraph(component)
            sub_components = split_into_subcomponents(subgraph, node_groups)
            for sub_component in sub_components:
                final_components.append({"nodes": sub_component, "status": "Partial"})
                
    print("=====> Show all final components <=====")
    show_graph_components(G, [ele['nodes'] for ele in final_components])
           
    # 整理连通分量为 DataFrame 格式
    output_rows = []

    for component in final_components:
        # 创建一个字典存储当前连通分量的匹配
        match_row = {"Status": component["status"]}
        for node in component['nodes']:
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
    sorted_columns = sorted(
        [col for col in final_matches_df.columns if col != "Status"],
        key=lambda x: (x.split('_')[0], x.split('_')[1])
    )
    final_matches_df = final_matches_df[["Status"] + sorted_columns]

    if save_to:
        final_matches_df.to_csv(save_to, index=False)
        print("Integration result has been saved to", save_to)
    return final_matches_df
            
    qqq
def median_strict_mode(match_infos, save_to): pass

def loose_mode(match_infos, save_to): pass

import lm_config as lmcfg
if __name__ == '__main__':
    '''Usage: python lm_integration.py'''
    # ss
    infos = {
        'ss': {
            'match_file_paths':[ val[lmcfg.Semantic_Method]['csv_path'] for key, val in lmcfg.Primary_Match_Infos.items()],# if key in ('DW_ESRI_Annual_LULC', 'DW_FNF4', 'DW_GL30', 'ESRI_Annual_LULC_FNF4', 'ESRI_Annual_LULC_GL30', 'FNF4_GL30')],
            'save_to': os.path.join(lmcfg.Integration_Result_Dir, 'eight_maps_mapping_result_sas.csv')
        },
        'cm': {
            'match_file_paths': [ val[lmcfg.Cooccurence_Method]['csv_path'] for key, val in lmcfg.Primary_Match_Infos.items() if key in ('DW_ESRI_Annual_LULC', 'DW_FNF4', 'DW_GL30', 'ESRI_Annual_LULC_FNF4', 'ESRI_Annual_LULC_GL30', 'FNF4_GL30')],
            'save_to': os.path.join(lmcfg.Integration_Result_Dir, 'four_maps_mapping_result_cm.csv')
        }
    }
    print(infos['cm']['match_file_paths'])
    integration_N_matches(**infos['cm'])