############ Utility Methods ############ 
import pandas as pd
import networkx as nx 

from collections import defaultdict

def load_legends(file_path):
    df = pd.read_csv(file_path, index_col=0)
    return df.to_dict()['Label']

def build_lm_graph(pairwise_matches, output_file):
    G = nx.DiGraph()

    # Add nodes and edges based on pairwise mutual matches
    for (map1_name, map2_name), matches in pairwise_matches.items():
        for match in matches:
            # Define nodes
            node1 = (map1_name, match[f"{map1_name}_Class_Code"], match[f"{map1_name}_Label"])
            node2 = (map2_name, match[f"{map2_name}_Class_Code"], match[f"{map2_name}_Label"])
            
            # Add nodes to the graph
            G.add_node(node1)
            G.add_node(node2)
            
            # Add edges with similarity score as the weight
            G.add_edge(node1, node2, weight=match[f'Score ({map1_name}-{map2_name})'])
            G.add_edge(node2, node1, weight=match[f'Score ({map2_name}-{map1_name})'])
    # save graph
    if output_file:
        nx.write_gexf(G, output_file)
    return G

def global_matching_consensus_graph_based(pairwise_matches, output_graph_file, output_csv_file):
    # construct and save the graph based on the pairwise matches.
    G = build_lm_graph(pairwise_matches, output_graph_file)
    # Identify connected components (groups of mutually matched classes)
    connected_components = list(nx.strongly_connected_components(G))
    # Prepare a DataFrame to store the global matching result with map names and class ids
    global_matching_df = []
    # Process each connected component to store mutually matched classes and map names
    for component in connected_components:
        group = []
        for map_name, class_code, class_label in component:
            group.append((map_name,  class_code, class_label))  # Store the (map_name, class_code, class_label) pair
        global_matching_df.append(group)
    # Save the global matching result to CSV
    mr_list = []
    for mr in global_matching_df:
        tmp_dict = defaultdict(list)
        for ele in mr:
            tmp_dict[ele[0]].append(f"{ele[1]} - {ele[2]}")
        mr_list.append(tmp_dict)
    pd.DataFrame(mr_list).fillna("").T.to_csv(output_csv_file)
    print(f"Global matching consensus saved as {output_graph_file} and {output_csv_file}")
    return global_matching_df
 
import argparse
def parse_args():
    parser = argparse.ArgumentParser(description="Initialize config with a YAML file.")
    parser.add_argument("--config", type=str, required=True, help="Path to the YAML file")
    return parser.parse_args()

