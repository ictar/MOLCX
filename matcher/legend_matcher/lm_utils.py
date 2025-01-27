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
 
def generate_bidirectional_matches_between_two_map(mapA_to_mapB_path, mapB_to_mapA_path, mapA_name, mapB_name, output_path):
    """
    Integrate bidirectional matches from two mapping result files.

    Parameters:
    - mapA_to_mapB_path: Path to MapA_MapB_mapping_result.csv
    - mapB_to_mapA_path: Path to MapB_MapA_mapping_result.csv
    - output_path: Path to save the integrated results

    Output:
    - A CSV file containing bidirectional matches with scores and labels.
    """
    # Load mapping results
    mapA_to_mapB = pd.read_csv(mapA_to_mapB_path)
    mapA_to_mapB = mapA_to_mapB.rename(columns={'Score': f'Score ({mapA_name}-{mapB_name})'})
    mapB_to_mapA = pd.read_csv(mapB_to_mapA_path)
    mapB_to_mapA = mapB_to_mapA.rename(columns={'Score': f'Score ({mapB_name}-{mapA_name})'})

    # Prepare sets for matched codes to avoid duplicate matches
    matched_A = set()
    matched_B = set()

    # List to store final results
    final_matches = []

    # Step 1: Perform bidirectional matching
    for _, row in mapA_to_mapB.iterrows():
        codeA = row[f'{mapA_name}_Class_Code']
        codeB = row[f'{mapB_name}_Class_Code']
        
        matched_BtoA = mapB_to_mapA[mapB_to_mapA[f'{mapB_name}_Class_Code'] == codeB]
        if (
            codeB in mapB_to_mapA[f'{mapB_name}_Class_Code'].values and
            codeA in matched_BtoA[f'{mapA_name}_Class_Code'].values
        ):
            if codeA not in matched_A and codeB not in matched_B:
                final_matches.append({
                    f'{mapA_name}_Class_Code': codeA,
                    f'{mapA_name}_Label': row[f'{mapA_name}_Label'],
                    f'{mapB_name}_Class_Code': codeB,
                    f'{mapB_name}_Label': row[f'{mapB_name}_Label'],
                    f'Score ({mapA_name}-{mapB_name})': row[f'Score ({mapA_name}-{mapB_name})'],
                    f'Score ({mapB_name}-{mapA_name})': matched_BtoA[matched_BtoA[f'{mapA_name}_Class_Code'] == codeA][f'Score ({mapB_name}-{mapA_name})'].values[0]
                })
                matched_A.add(codeA)
                matched_B.add(codeB)

    print(f"Bidirectional Match: {final_matches}\nMatched A is {matched_A}, while matched B is {matched_B}")
    
    # Step 2: Handle remaining matches based on highest Score
    remaining_mapA_to_mapB = mapA_to_mapB[~(mapA_to_mapB[f'{mapA_name}_Class_Code'].isin(matched_A) | mapA_to_mapB[f'{mapB_name}_Class_Code'].isin(matched_B))]
    remaining_mapB_to_mapA = mapB_to_mapA[~(mapB_to_mapA[f'{mapB_name}_Class_Code'].isin(matched_B) | mapB_to_mapA[f'{mapA_name}_Class_Code'].isin(matched_A))]

    # Combine remaining matches and sort by Score
    remaining_matches = pd.concat([remaining_mapA_to_mapB, remaining_mapB_to_mapA], ignore_index=True)
    # set Score by non-empty value of average 
    remaining_matches['Score'] = remaining_matches.apply(lambda x: x[f'Score ({mapA_name}-{mapB_name})'] if not pd.isna(x[f'Score ({mapA_name}-{mapB_name})']) else x[f'Score ({mapB_name}-{mapA_name})'], axis=1)
    remaining_matches = remaining_matches.sort_values(by='Score', ascending=False)
    print(f"Begin to unidirectional matches with priority for remaining matches: \n{remaining_matches[[f'{mapA_name}_Label', f'{mapB_name}_Label', f'Score ({mapA_name}-{mapB_name})', f'Score ({mapB_name}-{mapA_name})', 'Score']]}")
    for _, row in remaining_matches.iterrows():
        codeA = row[f'{mapA_name}_Class_Code']
        codeB = row[f'{mapB_name}_Class_Code']

        if codeA not in matched_A and codeB not in matched_B:
            print(f"Match {codeA} with {codeB}: {row.to_dict()}")
            final_matches.append({
                f'{mapA_name}_Class_Code': codeA,
                f'{mapA_name}_Label': row[f'{mapA_name}_Label'],
                f'{mapB_name}_Class_Code': codeB,
                f'{mapB_name}_Label': row[f'{mapB_name}_Label'],
                f'Score ({mapA_name}-{mapB_name})': row[f'Score ({mapA_name}-{mapB_name})'],
                f'Score ({mapB_name}-{mapA_name})': row[f'Score ({mapB_name}-{mapA_name})'],
            })
            matched_A.add(codeA)
            matched_B.add(codeB)

    # Convert final results to DataFrame
    final_df = pd.DataFrame(final_matches) if final_matches else pd.DataFrame(final_matches, columns=[f'{mapA_name}_Class_Code', f'{mapA_name}_Label', f'{mapB_name}_Class_Code', f'{mapB_name}_Label', f'Score ({mapA_name}-{mapB_name})', f'Score ({mapB_name}-{mapA_name})'])

    # Save the final results to CSV
    final_df.to_csv(output_path, index=False)
    print("Final Result:\n", final_df)
    
    return final_df
    
import argparse
def parse_args():
    parser = argparse.ArgumentParser(description="Initialize config with a YAML file.")
    parser.add_argument("--config", type=str, required=True, help="Path to the YAML file")
    return parser.parse_args()


if __name__ == '__main__':
    generate_bidirectional_matches_between_two_map(r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCAP\matcher\legend_matcher\result\ss_result\Model_all-MiniLM-L12-v2\DW_ESRI_Annual_LULC_mapping_result_sas.csv", r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCAP\matcher\legend_matcher\result\ss_result\Model_all-MiniLM-L12-v2\ESRI_Annual_LULC_DW_mapping_result_sas.csv", 'DW', 'ESRI_Annual_LULC', None)
    #generate_bidirectional_matches_between_two_map(r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCAP\matcher\legend_matcher\result\cm_result\GRASS\Africa\DW_ESRI_Annual_LULC_mapping_result_com.csv", r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCAP\matcher\legend_matcher\result\cm_result\GRASS\Africa\ESRI_Annual_LULC_DW_mapping_result_com.csv", 'DW', 'ESRI_Annual_LULC', None)