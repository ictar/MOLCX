"""TODO link class labels between different classified dataset based on the probability
"""
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import pandas as pd
import numpy as np

from clsfied_ref_matcher import classified_reference_matcher
from utils.timing import timing
from utils.path import make_sure_dir_exist
from utils.raster import align_tiles
from utils.process_bar import print_progress_bar

import networkx as nx 

############ Utility Methods ############ 

def load_legends(file_path):
    df = pd.read_csv(file_path, index_col=0)
    return df.to_dict()['Label']

def build_lm_graph(pairwise_matches, output_file):
    G = nx.Graph()

    # Add nodes and edges based on pairwise mutual matches
    for (map1_name, map2_name), matches in pairwise_matches.items():
        for match in matches:
            # Define nodes
            node1 = (map1_name, match[f"{map1_name}_Class_Code"], match[f"{map1_name}_Label"])
            node2 = (map2_name, match[f"{map2_name}_Class_Code"], match[f"{map2_name}_Label"])
            
            # Add nodes to the graph
            G.add_node(node1)
            G.add_node(node2)
            
            # Add an edge with similarity score as the weight
            G.add_edge(node1, node2, weight=match['Similarity_Score'])
    # save graph
    if output_file:
        nx.write_gexf(G, output_file)
    return G

def global_matching_consensus_graph_based(pairwise_matches, output_graph_file, output_csv_file):
    # construct and save the graph based on the pairwise matches.
    G = build_lm_graph(pairwise_matches, output_graph_file)
    # Identify connected components (groups of mutually matched classes)
    connected_components = list(nx.connected_components(G))
    # Prepare a DataFrame to store the global matching result with map names and class ids
    global_matching_df = []
    # Process each connected component to store mutually matched classes and map names
    for component in connected_components:
        group = []
        for map_name, class_code, class_label in component:
            group.append((map_name,  class_code, class_label))  # Store the (map_name, class_code, class_label) pair
        global_matching_df.append(group)
    # Convert to DataFrame and save the mutual matching groups as a CSV
    matching_results_df = pd.DataFrame(global_matching_df)
    # Save the global matching result to CSV
    matching_results_df.to_csv(output_csv_file, index=False, header=False)
    print(f"Global matching consensus saved as {output_graph_file} and {output_csv_file}")
    
############ Method 1: Based on Co-occurrence Matrix ############ 
def update_co_occurrence_matrix(cc_matrix, data1, data2, nodata_values1, nodata_values2):
    """
    Updates the co-occurrence matrix for two aligned tiles, considering multiple nodata values.
    
    Parameters:
    - data1, data2: 2D numpy arrays representing the aligned tiles from two maps.
    - cc_matrix: pandas DataFrame to update with co-occurrence counts.
    - nodata_values1: List of nodata values for tile1.
    - nodata_values2: List of nodata values for tile2.
    """
    # check if the maps have the same shape
    assert data1.shape == data2.shape, "Maps must have the same shape."
    
    if cc_matrix is None:
        cc_matrix = pd.DataFrame()

    # filter nodata
    # Convert nodata values to sets for efficient lookups
    nodata_values1 = set(nodata_values1) if nodata_values1 is not None else set()
    nodata_values2 = set(nodata_values2) if nodata_values2 is not None else set()
    valid_mask = (~np.isin(data1, nodata_values1)) & (~np.isin(data2, nodata_values2))
    data1_valid = data1[valid_mask]
    data2_valid = data2[valid_mask]

    # Count occurrences of each class pair and update the matrix
    unique_pairs = pd.DataFrame({
        'class_map1': data1_valid.flatten(),
        'class_map2': data2_valid.flatten()
    }).value_counts().reset_index(name='count')

    # Update the co-occurrence matrix with the counts
    for _, row in unique_pairs.iterrows():
        class1, class2, count = row['class_map1'], row['class_map2'], row['count']
        # if the class not in the co-occurence matrix, add it
        if class1 not in cc_matrix.index:
            cc_matrix.loc[class1, :] = 0
        if class2 not in cc_matrix.columns:
            cc_matrix.loc[:, class2] = 0
        # update value
        cc_matrix.loc[class1, class2] += count
    return cc_matrix
            
def normalize_matrix(matrix):
    return matrix.div(matrix.sum(axis=1), axis=0)

@timing
def lm_cocm_between_two_mapset(mapinfo1, mapinfo2, save_dir):
    # load all tifs  in tow mapsets and generate a list of matching pair
    tile_match_df = classified_reference_matcher(mapinfo1['tif_dir'], mapinfo2['tif_dir'], dst_csv=None, dst_file=None, clsfied_column_name=f'{mapinfo1['name']}_location', geo_column_name='geometry', ref_column_name=f'{mapinfo2['name']}_location')
    tile_pairs = list(zip(tile_match_df[f'{mapinfo1['name']}_location'], tile_match_df[f'{mapinfo2['name']}_location']))
    map1_legend = load_legends(mapinfo1["legend_path"])
    map2_legend = load_legends(mapinfo2["legend_path"])

    print(f"Co-occurrence between Map ({mapinfo1['name']}) and Map ({mapinfo2['name']}):")
    cc_matrix = pd.DataFrame()
    for idx, (tile1_path, tile2_path) in enumerate(tile_pairs):
        # Align the tiles to the same CRS, resolution, and extent
        data1, data2, nodata1, nodata2 = align_tiles(tile1_path, tile2_path)
        
        # Update the co-occurrence matrix with the current aligned tiles
        cc_matrix = update_co_occurrence_matrix(cc_matrix, data1, data2, [nodata1]+mapinfo1.get('nodatas', []), [nodata2]+mapinfo2.get('nodatas', []))
        print_progress_bar(idx+1, len(tile_pairs), prefix="[Update Co-occurrence Matrix]")
    # Maximum likelihood matching
    mapping1 = cc_matrix.idxmax(axis=1) # find the best match for each class in Map 1
    mapping2 = cc_matrix.idxmax(axis=0) # find the best match for each class in Map 2
    # Filter mutual matches were each class is the other's best match
    mutual_matches = [
        {
            f"{mapinfo1['name']}_Class_Code": class1,
            f"{mapinfo1['name']}_Label": map1_legend.get(class1),
            f"{mapinfo2['name']}_Class_Code": class2,
            f"{mapinfo2['name']}_Label": {map2_legend.get(class2)},
            "Similarity_Score": 0, # Not saved yet
        }
        for class1, class2 in mapping1.items() if mapping2[class2] == class1
    ]
    
    #print(f"Maximum likelihood matching result:{mapping}")
    # update names
    cc_matrix.index.name = mapinfo1['name']
    cc_matrix.columns.name = mapinfo2['name']
    cc_matrix = cc_matrix.rename(index=map1_legend, columns=map2_legend)

    # save result
    make_sure_dir_exist(save_dir)
    cc_matrix.to_csv(os.path.join(save_dir, f"{mapinfo1['name']}_{mapinfo2['name']}_co_occurrence_matrix.csv"))
    
    mapping_df = pd.DataFrame({
        mapinfo1['name']: mapping1.index.map(map1_legend),
        f"matched_{mapinfo2['name']}": mapping1.map(map2_legend),
    })
    #print(f"Legend Mapping based on the maximum likelihood is : {mapping_df}")
    mapping_df.to_csv(os.path.join(save_dir, f"{mapinfo1['name']}_{mapinfo2['name']}_mapping_result_ccm.csv"), index=False)
    
    mapping_df = pd.DataFrame({
        mapinfo2['name']: mapping2.index.map(map2_legend),
        f"matched_{mapinfo1['name']}": mapping2.map(map1_legend),
    })
    #print(f"Legend Mapping based on the maximum likelihood is (Reversed): {mapping_df}")
    mapping_df.to_csv(os.path.join(save_dir, f"{mapinfo2['name']}_{mapinfo1['name']}_mapping_result_ccm.csv"), index=False)
    # mutual result
    pd.DataFrame(mutual_matches).to_csv(os.path.join(save_dir, f"{mapinfo2['name']}_{mapinfo1['name']}_mut_mapping_result_ccm.csv"), index=False)

    return mutual_matches


@timing
def legends_matcher_based_on_cooccurence_matrix(map_list, res_dir):
    """matching lenged between multiple LULC maps based on co-occurrence matrix

    Args:
        map_list (list): list of map info, including map name, map tif path, map legend path and map nodata list
    """
    # Dictionary to store pairwise matches
    pairwise_matches = {}
    num_maps = len(map_list)
    # calculate the cooccurrence matrix for each pair and find the max links
    for i in range(num_maps):
        for j in range(i+1, num_maps):
            map1, map2 = map_list[i], map_list[j]
            # Perform bidirectional matching
            pairwise_matches[(map1['name'], map2['name'])] = lm_cocm_between_two_mapset(map1, map2, res_dir)
            
    # graph-based matching consensus
    global_matching_consensus_graph_based(pairwise_matches,
        os.path.join(res_dir, "legend_matching_graph_ccm.gexf"),
        os.path.join(res_dir, "global_legend_matching_groups_ccm.csv")
    )
    
    
############ Method 2: Based on Semantic Affinity Scores   ############   
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
from scipy.optimize import linear_sum_assignment
from itertools import combinations

# Load and process legend data
def load_and_embed(legend_path, model):
    data = pd.read_csv(legend_path)
    # Combine Label and Description
    data['text'] = data.apply(lambda row: row['Label'] if pd.isna(row['Description']) else f"{row['Label']}. {row['Description']}", axis=1)
    # Generate embeddings for each entry
    embeddings = model.encode(data['text'].tolist(), convert_to_numpy=True)
    return data, embeddings

@timing     
def legend_matcher_based_on_semantic_affinity_scores(map_list, res_dir, model_name='sentence-transformers/all-MiniLM-L6-v2', similar_threshold=0.5):
    # Load the model for embedding calculation
    model = SentenceTransformer(model_name)
    # Store mutual matches for each pair of maps
    pairwise_matches = {}
    # Load and embed
    for idx in range(len(map_list)):
        map_list[idx]['embedding_infos'] = load_and_embed(map_list[idx]['legend_path'], model)

    # Iterate through each distinct map pair
    for i in range(len(map_list)):
        for j in range(i + 1, len(map_list)):
            # Load data and embeddings for both maps
            map1, map2 = map_list[i], map_list[j]
            data1, embeddings1 = map1['embedding_infos']
            data2, embeddings2 = map2['embedding_infos']
            
            # Calculate cosine similarity between every class pair from map1 and map2
            similarity_matrix = cosine_similarity(embeddings1, embeddings2)
            
            # For each class in map1, find the best match in map2
            map1_best_matches = [
                {
                    f"{map1['name']}_Class_Code": data1.iloc[idx1]['Class Code'],
                    f"{map1['name']}_Label": data1.iloc[idx1]['Label'],
                    f"{map2['name']}_Class_Code": data2.iloc[np.argmax(similarity_matrix[idx1])]['Class Code'],
                    f"{map2['name']}_Label": data2.iloc[np.argmax(similarity_matrix[idx1])]['Label'],
                    "Similarity_Score": similarity_matrix[idx1, np.argmax(similarity_matrix[idx1])]
                }
                for idx1 in range(len(data1))
            ]
            
            # For each class in map2, find the best match in map1
            map2_best_matches = [
                {
                    f"{map2['name']}_Class_Code": data2.iloc[idx2]['Class Code'],
                    f"{map2['name']}_Label": data2.iloc[idx2]['Label'],
                    f"{map1['name']}_Class_Code": data1.iloc[np.argmax(similarity_matrix[:, idx2])]['Class Code'],
                    f"{map1['name']}_Label": data1.iloc[np.argmax(similarity_matrix[:, idx2])]['Label'],
                    "Similarity_Score": similarity_matrix[np.argmax(similarity_matrix[:, idx2]), idx2]
                }
                for idx2 in range(len(data2))
            ]
            
            # Filter for mutual best matches and add the similarity score
            map1_class_code_str, map1_label_str = f"{map1['name']}_Class_Code", f"{map1['name']}_Label"
            map2_class_code_str, map2_label_str = f"{map2['name']}_Class_Code", f"{map2['name']}_Label"
            mutual_matches = [
                {
                    map1_class_code_str: class1[map1_class_code_str],
                    map1_label_str: class1[map1_label_str],
                    map2_class_code_str: class1[map2_class_code_str],
                    map2_label_str: class1[map2_label_str],
                    "Similarity_Score": class1['Similarity_Score']
                }
                for class1 in map1_best_matches
                for class2 in map2_best_matches
                if (class1[map1_class_code_str] == class2[map1_class_code_str] and
                    class1[map2_class_code_str] == class2[map2_class_code_str])
            ]
            
            #print(map1_best_matches)
            #print(map2_best_matches)
            #print(mutual_matches)

            # Save individual best matches to CSV
            make_sure_dir_exist(res_dir)
            pd.DataFrame(map1_best_matches).to_csv(os.path.join(res_dir, f"{map1['name']}_{map2['name']}_mapping_result_sas.csv"), index=False)
            pd.DataFrame(map2_best_matches).to_csv(os.path.join(res_dir, f"{map2['name']}_{map1['name']}_mapping_result_sas.csv"), index=False)

            # Save mutual matches to CSV
            pd.DataFrame(mutual_matches).to_csv(os.path.join(res_dir, f"{map1['name']}_{map2['name']}_mut_mapping_result_sas.csv"), index=False)

            pairwise_matches[(map1['name'], map2['name'])] = mutual_matches

    # graph-based matching consensus
    global_matching_consensus_graph_based(pairwise_matches,
        os.path.join(res_dir, "legend_matching_graph_sas.gexf"),
        os.path.join(res_dir, "global_legend_matching_groups_sas.csv")
    )

if __name__ == '__main__':
    maps_info = [
        {'name': '', 'tif_dir': '', 'legend_path': ''},
        {'name': '', 'tif_dir': '', 'legend_path': ''},
    ]
    res_dir = r'result'
    legends_matcher_based_on_cooccurence_matrix(maps_info, res_dir)