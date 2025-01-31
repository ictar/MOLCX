import os
import yaml
import pathlib

Is_Config_Initiated = False
Map_Legend_Base_Dir = ''
REGION = ''
YEAR = 2019
Map_Data_Base_Dir = ''
Map_List = []

# const
Manual_Method = "manual"
Semantic_Method = "semantic_similarity"
Cooccurence_Method = "cooccurrence_matrix"
Ensemble_Method = "ensemble"

Base_Result_Dir = ''
# For method 1, based on co-occurrence matrix
CM_Result_Dir = ""
CM_Env_Mode = 'RAW'

# For method 2, based on semantic similarity
STModel_Name = 'sentence-transformers/all-MiniLM-L12-v2'
#STModel_Name = 'sentence-transformers/all-mpnet-base-v2'
SS_Result_Dir = ""

# Sampling
Samples_File = ""
Samples_Dir = ""

# Primary match infos
Primary_Match_Infos = {'DW_ESRI_Annual_LULC': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\DW_ESRI_Annual_LULC_mut_mapping_result_manual.csv',
   'csv_fn': 'DW_ESRI_Annual_LULC_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\DW_ESRI_Annual_LULC_mut_mapping_result_com.csv',
   'csv_fn': 'DW_ESRI_Annual_LULC_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\DW_ESRI_Annual_LULC_mut_mapping_result_sas.csv',
   'csv_fn': 'DW_ESRI_Annual_LULC_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\DW_ESRI_Annual_LULC_mapping_result_ensemble.csv',
   'csv_fn': 'DW_ESRI_Annual_LULC_mapping_result_ensemble.csv'}},
 'DW_FNF4': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\DW_FNF4_mut_mapping_result_manual.csv',
   'csv_fn': 'DW_FNF4_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\DW_FNF4_mut_mapping_result_com.csv',
   'csv_fn': 'DW_FNF4_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\DW_FNF4_mut_mapping_result_sas.csv',
   'csv_fn': 'DW_FNF4_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\DW_FNF4_mapping_result_ensemble.csv',
   'csv_fn': 'DW_FNF4_mapping_result_ensemble.csv'}},
 'DW_GISD30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\DW_GISD30_mut_mapping_result_manual.csv',
   'csv_fn': 'DW_GISD30_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\DW_GISD30_mut_mapping_result_com.csv',
   'csv_fn': 'DW_GISD30_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\DW_GISD30_mut_mapping_result_sas.csv',
   'csv_fn': 'DW_GISD30_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\DW_GISD30_mapping_result_ensemble.csv',
   'csv_fn': 'DW_GISD30_mapping_result_ensemble.csv'}},
 'DW_GL30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\DW_GL30_mut_mapping_result_manual.csv',
   'csv_fn': 'DW_GL30_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\DW_GL30_mut_mapping_result_com.csv',
   'csv_fn': 'DW_GL30_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\DW_GL30_mut_mapping_result_sas.csv',
   'csv_fn': 'DW_GL30_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\DW_GL30_mapping_result_ensemble.csv',
   'csv_fn': 'DW_GL30_mapping_result_ensemble.csv'}},
 'DW_GLC_FCS30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\DW_GLC_FCS30_mut_mapping_result_manual.csv',
   'csv_fn': 'DW_GLC_FCS30_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\DW_GLC_FCS30_mut_mapping_result_com.csv',
   'csv_fn': 'DW_GLC_FCS30_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\DW_GLC_FCS30_mut_mapping_result_sas.csv',
   'csv_fn': 'DW_GLC_FCS30_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\DW_GLC_FCS30_mapping_result_ensemble.csv',
   'csv_fn': 'DW_GLC_FCS30_mapping_result_ensemble.csv'}},
 'DW_GSW': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\DW_GSW_mut_mapping_result_manual.csv',
   'csv_fn': 'DW_GSW_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\DW_GSW_mut_mapping_result_com.csv',
   'csv_fn': 'DW_GSW_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\DW_GSW_mut_mapping_result_sas.csv',
   'csv_fn': 'DW_GSW_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\DW_GSW_mapping_result_ensemble.csv',
   'csv_fn': 'DW_GSW_mapping_result_ensemble.csv'}},
 'DW_WSF': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\DW_WSF_mut_mapping_result_manual.csv',
   'csv_fn': 'DW_WSF_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\DW_WSF_mut_mapping_result_com.csv',
   'csv_fn': 'DW_WSF_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\DW_WSF_mut_mapping_result_sas.csv',
   'csv_fn': 'DW_WSF_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\DW_WSF_mapping_result_ensemble.csv',
   'csv_fn': 'DW_WSF_mapping_result_ensemble.csv'}},
 'ESRI_Annual_LULC_FNF4': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\ESRI_Annual_LULC_FNF4_mut_mapping_result_manual.csv',
   'csv_fn': 'ESRI_Annual_LULC_FNF4_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\ESRI_Annual_LULC_FNF4_mut_mapping_result_com.csv',
   'csv_fn': 'ESRI_Annual_LULC_FNF4_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\ESRI_Annual_LULC_FNF4_mut_mapping_result_sas.csv',
   'csv_fn': 'ESRI_Annual_LULC_FNF4_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\ESRI_Annual_LULC_FNF4_mapping_result_ensemble.csv',
   'csv_fn': 'ESRI_Annual_LULC_FNF4_mapping_result_ensemble.csv'}},
 'ESRI_Annual_LULC_GISD30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\ESRI_Annual_LULC_GISD30_mut_mapping_result_manual.csv',
   'csv_fn': 'ESRI_Annual_LULC_GISD30_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\ESRI_Annual_LULC_GISD30_mut_mapping_result_com.csv',
   'csv_fn': 'ESRI_Annual_LULC_GISD30_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\ESRI_Annual_LULC_GISD30_mut_mapping_result_sas.csv',
   'csv_fn': 'ESRI_Annual_LULC_GISD30_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\ESRI_Annual_LULC_GISD30_mapping_result_ensemble.csv',
   'csv_fn': 'ESRI_Annual_LULC_GISD30_mapping_result_ensemble.csv'}},
 'ESRI_Annual_LULC_GL30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\ESRI_Annual_LULC_GL30_mut_mapping_result_manual.csv',
   'csv_fn': 'ESRI_Annual_LULC_GL30_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\ESRI_Annual_LULC_GL30_mut_mapping_result_com.csv',
   'csv_fn': 'ESRI_Annual_LULC_GL30_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\ESRI_Annual_LULC_GL30_mut_mapping_result_sas.csv',
   'csv_fn': 'ESRI_Annual_LULC_GL30_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\ESRI_Annual_LULC_GL30_mapping_result_ensemble.csv',
   'csv_fn': 'ESRI_Annual_LULC_GL30_mapping_result_ensemble.csv'}},
 'ESRI_Annual_LULC_GLC_FCS30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\ESRI_Annual_LULC_GLC_FCS30_mut_mapping_result_manual.csv',
   'csv_fn': 'ESRI_Annual_LULC_GLC_FCS30_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\ESRI_Annual_LULC_GLC_FCS30_mut_mapping_result_com.csv',
   'csv_fn': 'ESRI_Annual_LULC_GLC_FCS30_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\ESRI_Annual_LULC_GLC_FCS30_mut_mapping_result_sas.csv',
   'csv_fn': 'ESRI_Annual_LULC_GLC_FCS30_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\ESRI_Annual_LULC_GLC_FCS30_mapping_result_ensemble.csv',
   'csv_fn': 'ESRI_Annual_LULC_GLC_FCS30_mapping_result_ensemble.csv'}},
 'ESRI_Annual_LULC_GSW': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\ESRI_Annual_LULC_GSW_mut_mapping_result_manual.csv',
   'csv_fn': 'ESRI_Annual_LULC_GSW_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\ESRI_Annual_LULC_GSW_mut_mapping_result_com.csv',
   'csv_fn': 'ESRI_Annual_LULC_GSW_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\ESRI_Annual_LULC_GSW_mut_mapping_result_sas.csv',
   'csv_fn': 'ESRI_Annual_LULC_GSW_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\ESRI_Annual_LULC_GSW_mapping_result_ensemble.csv',
   'csv_fn': 'ESRI_Annual_LULC_GSW_mapping_result_ensemble.csv'}},
 'ESRI_Annual_LULC_WSF': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\ESRI_Annual_LULC_WSF_mut_mapping_result_manual.csv',
   'csv_fn': 'ESRI_Annual_LULC_WSF_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\ESRI_Annual_LULC_WSF_mut_mapping_result_com.csv',
   'csv_fn': 'ESRI_Annual_LULC_WSF_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\ESRI_Annual_LULC_WSF_mut_mapping_result_sas.csv',
   'csv_fn': 'ESRI_Annual_LULC_WSF_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\ESRI_Annual_LULC_WSF_mapping_result_ensemble.csv',
   'csv_fn': 'ESRI_Annual_LULC_WSF_mapping_result_ensemble.csv'}},
 'FNF4_GISD30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\FNF4_GISD30_mut_mapping_result_manual.csv',
   'csv_fn': 'FNF4_GISD30_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\FNF4_GISD30_mut_mapping_result_com.csv',
   'csv_fn': 'FNF4_GISD30_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\FNF4_GISD30_mut_mapping_result_sas.csv',
   'csv_fn': 'FNF4_GISD30_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\FNF4_GISD30_mapping_result_ensemble.csv',
   'csv_fn': 'FNF4_GISD30_mapping_result_ensemble.csv'}},
 'FNF4_GL30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\FNF4_GL30_mut_mapping_result_manual.csv',
   'csv_fn': 'FNF4_GL30_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\FNF4_GL30_mut_mapping_result_com.csv',
   'csv_fn': 'FNF4_GL30_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\FNF4_GL30_mut_mapping_result_sas.csv',
   'csv_fn': 'FNF4_GL30_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\FNF4_GL30_mapping_result_ensemble.csv',
   'csv_fn': 'FNF4_GL30_mapping_result_ensemble.csv'}},
 'FNF4_GLC_FCS30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\FNF4_GLC_FCS30_mut_mapping_result_manual.csv',
   'csv_fn': 'FNF4_GLC_FCS30_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\FNF4_GLC_FCS30_mut_mapping_result_com.csv',
   'csv_fn': 'FNF4_GLC_FCS30_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\FNF4_GLC_FCS30_mut_mapping_result_sas.csv',
   'csv_fn': 'FNF4_GLC_FCS30_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\FNF4_GLC_FCS30_mapping_result_ensemble.csv',
   'csv_fn': 'FNF4_GLC_FCS30_mapping_result_ensemble.csv'}},
 'FNF4_GSW': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\FNF4_GSW_mut_mapping_result_manual.csv',
   'csv_fn': 'FNF4_GSW_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\FNF4_GSW_mut_mapping_result_com.csv',
   'csv_fn': 'FNF4_GSW_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\FNF4_GSW_mut_mapping_result_sas.csv',
   'csv_fn': 'FNF4_GSW_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\FNF4_GSW_mapping_result_ensemble.csv',
   'csv_fn': 'FNF4_GSW_mapping_result_ensemble.csv'}},
 'FNF4_WSF': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\FNF4_WSF_mut_mapping_result_manual.csv',
   'csv_fn': 'FNF4_WSF_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\FNF4_WSF_mut_mapping_result_com.csv',
   'csv_fn': 'FNF4_WSF_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\FNF4_WSF_mut_mapping_result_sas.csv',
   'csv_fn': 'FNF4_WSF_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\FNF4_WSF_mapping_result_ensemble.csv',
   'csv_fn': 'FNF4_WSF_mapping_result_ensemble.csv'}},
 'GISD30_GL30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GISD30_GL30_mut_mapping_result_manual.csv',
   'csv_fn': 'GISD30_GL30_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GISD30_GL30_mut_mapping_result_com.csv',
   'csv_fn': 'GISD30_GL30_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GISD30_GL30_mut_mapping_result_sas.csv',
   'csv_fn': 'GISD30_GL30_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\GISD30_GL30_mapping_result_ensemble.csv',
   'csv_fn': 'GISD30_GL30_mapping_result_ensemble.csv'}},
 'GISD30_GLC_FCS30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GISD30_GLC_FCS30_mut_mapping_result_manual.csv',
   'csv_fn': 'GISD30_GLC_FCS30_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GISD30_GLC_FCS30_mut_mapping_result_com.csv',
   'csv_fn': 'GISD30_GLC_FCS30_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GISD30_GLC_FCS30_mut_mapping_result_sas.csv',
   'csv_fn': 'GISD30_GLC_FCS30_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\GISD30_GLC_FCS30_mapping_result_ensemble.csv',
   'csv_fn': 'GISD30_GLC_FCS30_mapping_result_ensemble.csv'}},
 'GISD30_GSW': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GISD30_GSW_mut_mapping_result_manual.csv',
   'csv_fn': 'GISD30_GSW_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GISD30_GSW_mut_mapping_result_com.csv',
   'csv_fn': 'GISD30_GSW_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GISD30_GSW_mut_mapping_result_sas.csv',
   'csv_fn': 'GISD30_GSW_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\GISD30_GSW_mapping_result_ensemble.csv',
   'csv_fn': 'GISD30_GSW_mapping_result_ensemble.csv'}},
 'GISD30_WSF': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GISD30_WSF_mut_mapping_result_manual.csv',
   'csv_fn': 'GISD30_WSF_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GISD30_WSF_mut_mapping_result_com.csv',
   'csv_fn': 'GISD30_WSF_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GISD30_WSF_mut_mapping_result_sas.csv',
   'csv_fn': 'GISD30_WSF_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\GISD30_WSF_mapping_result_ensemble.csv',
   'csv_fn': 'GISD30_WSF_mapping_result_ensemble.csv'}},
 'GL30_GLC_FCS30': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GL30_GLC_FCS30_mut_mapping_result_manual.csv',
   'csv_fn': 'GL30_GLC_FCS30_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GL30_GLC_FCS30_mut_mapping_result_com.csv',
   'csv_fn': 'GL30_GLC_FCS30_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GL30_GLC_FCS30_mut_mapping_result_sas.csv',
   'csv_fn': 'GL30_GLC_FCS30_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\GL30_GLC_FCS30_mapping_result_ensemble.csv',
   'csv_fn': 'GL30_GLC_FCS30_mapping_result_ensemble.csv'}},
 'GL30_GSW': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GL30_GSW_mut_mapping_result_manual.csv',
   'csv_fn': 'GL30_GSW_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GL30_GSW_mut_mapping_result_com.csv',
   'csv_fn': 'GL30_GSW_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GL30_GSW_mut_mapping_result_sas.csv',
   'csv_fn': 'GL30_GSW_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\GL30_GSW_mapping_result_ensemble.csv',
   'csv_fn': 'GL30_GSW_mapping_result_ensemble.csv'}},
 'GL30_WSF': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GL30_WSF_mut_mapping_result_manual.csv',
   'csv_fn': 'GL30_WSF_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GL30_WSF_mut_mapping_result_com.csv',
   'csv_fn': 'GL30_WSF_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GL30_WSF_mut_mapping_result_sas.csv',
   'csv_fn': 'GL30_WSF_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\GL30_WSF_mapping_result_ensemble.csv',
   'csv_fn': 'GL30_WSF_mapping_result_ensemble.csv'}},
 'GLC_FCS30_GSW': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GLC_FCS30_GSW_mut_mapping_result_manual.csv',
   'csv_fn': 'GLC_FCS30_GSW_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GLC_FCS30_GSW_mut_mapping_result_com.csv',
   'csv_fn': 'GLC_FCS30_GSW_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GLC_FCS30_GSW_mut_mapping_result_sas.csv',
   'csv_fn': 'GLC_FCS30_GSW_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\GLC_FCS30_GSW_mapping_result_ensemble.csv',
   'csv_fn': 'GLC_FCS30_GSW_mapping_result_ensemble.csv'}},
 'GLC_FCS30_WSF': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GLC_FCS30_WSF_mut_mapping_result_manual.csv',
   'csv_fn': 'GLC_FCS30_WSF_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GLC_FCS30_WSF_mut_mapping_result_com.csv',
   'csv_fn': 'GLC_FCS30_WSF_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GLC_FCS30_WSF_mut_mapping_result_sas.csv',
   'csv_fn': 'GLC_FCS30_WSF_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\GLC_FCS30_WSF_mapping_result_ensemble.csv',
   'csv_fn': 'GLC_FCS30_WSF_mapping_result_ensemble.csv'}},
 'GSW_WSF': {'manual': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\Processing_and_data_descriptions\\Legend_matching\\ensemble_method\\crosswalk\\GSW_WSF_mut_mapping_result_manual.csv',
   'csv_fn': 'GSW_WSF_mut_mapping_result_manual.csv'},
  'cooccurrence_matrix': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\cm_result\\GRASS\\Africa\\GSW_WSF_mut_mapping_result_com.csv',
   'csv_fn': 'GSW_WSF_mut_mapping_result_com.csv'},
  'semantic_similarity': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ss_result\\Model_all-MiniLM-L12-v2\\GSW_WSF_mut_mapping_result_sas.csv',
   'csv_fn': 'GSW_WSF_mut_mapping_result_sas.csv'},
  'ensemble': {'csv_path': 'C:\\Users\\XU\\OneDrive - Politecnico di Milano\\CCI HRLC\\Phase2\\MOLCAP\\matcher\\legend_matcher\\result\\ensemble_result\\GSW_WSF_mapping_result_ensemble.csv',
   'csv_fn': 'GSW_WSF_mapping_result_ensemble.csv'}}}

# Ensemble
Ensemble_Weights = {
    Manual_Method: 0.4,  # manual
    Semantic_Method: 0.3,  # semantic similarity
    Cooccurence_Method: 0.3  # co-occurrence matrix
}
Ensemble_Result_Dir = r"./result/ensemble_result"

# Integration
Integration_Result_Dir = r"./result/integrate_result"

# Validation
MOLCA_Label_Mapping = {5: 'Shrubland', 7: 'Grassland', 20: 'Forest', 8: 'Cropland', 9: 'Wetland', 11: 'Lichens and mosses', 12: 'Bareland', 13: 'Built-up', 15: 'Water', 16: 'Permanent ice and snow'}
Validation_Result_Dir = r"./result/validation_result"

def load_config(conf_path):
    print(f"Loading config: {conf_path}")
    with open(conf_path, 'r') as f:
        return yaml.load(stream=f.read(), Loader=yaml.FullLoader)
    
def init_config(conf_path):
    global Is_Config_Initiated
    if Is_Config_Initiated:
        print(f"Configuration has already been initiated!")
        return
    yconf = load_config(conf_path)
    #print(f"Config:\n{yconf}")
    
    # handle base input
    global Map_Legend_Base_Dir, Map_Data_Base_Dir, REGION, YEAR
    Map_Legend_Base_Dir = yconf.get('Map_Legend_Base_Dir', '')
    REGION = yconf.get('REGION', '')
    YEAR = yconf.get('YEAR', 0)
    Map_Data_Base_Dir = os.path.join(yconf.get('Map_Data_Base_Base_Dir', ''), REGION, str(YEAR))
    # handle Map_List
    global Map_List
    map_list = yconf.get('Map_List', [])
    for item in map_list:
        if item['legend_path']:
            item['legend_path'] = os.path.join(Map_Legend_Base_Dir, item['legend_path'])
        if item['tif_dir']:
            item['tif_dir'] = os.path.join(Map_Data_Base_Dir, item['tif_dir'])
        Map_List.append(item)
    # handle process config
    global STModel_Name, CM_Env_Mode
    STModel_Name = yconf.get('STModel_Name', STModel_Name)
    CM_Env_Mode = yconf.get('CM_Env_Mode', CM_Env_Mode).upper()
    # handle output
    global Base_Result_Dir, CM_Result_Dir, SS_Result_Dir
    Base_Result_Dir = yconf.get('Base_Result_Dir', '')
    CM_Result_Dir = os.path.join(Base_Result_Dir, "cm_result", CM_Env_Mode, REGION)
    SS_Result_Dir = os.path.join(Base_Result_Dir, "ss_result", "Model_"+STModel_Name.split('/')[-1])
    
    # handle sample
    global Samples_File, Samples_Dir
    Samples_File = yconf.get('Samples_File', '')
    Samples_Dir = os.path.join(Base_Result_Dir, "samples")
    
    
    print(f"Initiate Configuration Finished!")
    Is_Config_Initiated = True
    
    # save configuration
    dump_config()
    
def dump_config():
    gvars = {k: v for k, v in globals().items() if not k.startswith("_") and k not in ('os', 'yaml', 'pathlib', 'load_config', 'init_config', 'dump_config')}
    if CM_Result_Dir:
        pathlib.Path(CM_Result_Dir).mkdir(parents=True, exist_ok=True)
        with open(os.path.join(CM_Result_Dir, "config.yaml"), 'w') as f:
            yaml.dump(gvars, f, default_flow_style=False, allow_unicode=True)
    if SS_Result_Dir:
        pathlib.Path(SS_Result_Dir).mkdir(parents=True, exist_ok=True)
        with open(os.path.join(SS_Result_Dir, "config.yaml"), 'w') as f:
            yaml.dump(gvars, f, default_flow_style=False, allow_unicode=True)