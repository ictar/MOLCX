import os
Map_Legend_Base_Dir = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\Processing_and_data_descriptions\CCI_HRLC_data_collection" 
REGION = 'Africa'
YEAR = 2019
Map_Data_Base_Dir = os.path.join(r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\Existing_products", REGION, str(YEAR))
Map_List = [
    {'name': 'AUE',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'AUE\\AUE_legend.csv'),
    'tif_dir': ''},
    {'name': 'DW',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'Dynamic World\\DW_legend.csv'),
    'tif_dir': os.path.join(Map_Data_Base_Dir, "DynamicWorld_2019")},
    {'name': 'ESA_WC',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'ESA WorldCover\\ESA_WC_legend.csv'),
    'tif_dir': ''},
    {'name': 'ESA-DUE-GlobPermafrost',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'ESA-DUE-GlobPermafrost\\ESA-DUE-GlobPermafrost_legend.csv'),
    'tif_dir': ''},
    {'name': 'ESRI_Annual_LULC',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'ESRI 10m Annual Land Use Land Cover\\ESRI_Annual_LULC_legend.csv'),
    'tif_dir': os.path.join(Map_Data_Base_Dir, "ESRI_Annual_LULC_2019"), 'nodatas': [10]},
    {'name': 'FNF',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'FNF\\FNF_legend.csv'),
    'tif_dir': ''},
    {'name': 'FNF4',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'FNF\\FNF4_legend.csv'),
    'tif_dir': os.path.join(Map_Data_Base_Dir, "FNF4_2019"), 'nodatas': [0]},
    {'name': 'FROM_GLC_2010',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'FROM_GLC\\FROM_GLC_2010_legend.csv'),
    'tif_dir': ''},
    {'name': 'FROM_GLC_2015',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'FROM_GLC\\FROM_GLC_2015_legend.csv'),
    'tif_dir': ''},
    {'name': 'FROM_GLC_2017',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'FROM_GLC\\FROM_GLC_2017_legend.csv'),
    'tif_dir': ''},
    {'name': 'GHS_BU',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'GHS BU\\GHS_BU_legend.csv'),
    'tif_dir': ''},
    {'name': 'GHS_BU_GLOBE_R2023A',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'GHS BU\\GHS_BU_GLOBE_R2023A_legend.csv'),
    'tif_dir': ''},
    {'name': 'GISD30',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'GISD30\\GISD30_legend.csv'),
    'tif_dir': os.path.join(Map_Data_Base_Dir, 'GISD30_2019'), 'nodatas': [1,2,3,4,5,6,7]}, # set data of other years as nodata. if `YEAR` changes, must check this one accordingly.
    {'name': 'GL30',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'GL30\\GL30_legend.csv'),
    'tif_dir':  os.path.join(Map_Data_Base_Dir, 'GL30_2019'), 'nodatas': [0]},
    {'name': 'GLanCE',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'GLanCE\\GLanCE_legend.csv'),
    'tif_dir': ''},
    {'name': 'GLC_FCS30',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'GLC_FCS30\\GLC_FCS30_legend.csv'),
    'tif_dir': os.path.join(Map_Data_Base_Dir, 'GLC_FCS30D_2019'), 'band': 20, 'nodatas': [0,255]},
    {'name': 'GFC',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'Global Forest Cover\\GFC_legend.csv'),
    'tif_dir': ''},
    {'name': 'GSW',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'GSW\\GSW_legend.csv'),
    'tif_dir': os.path.join(Map_Data_Base_Dir, 'GSW_Yearly_2019'), 'nodatas': [0]},
    {'name': 'GUF',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'GUF\\GUF_legend.csv'),
    'tif_dir': ''},
    {'name': 'GWL_FCS30',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'GWL_FCS30\\GWL_FCS30_legend.csv'),
    'tif_dir': ''},
    {'name': 'HansenGFC',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'Hansen Global Forest Change\\HansenGFC_legend.csv'),
    'tif_dir': ''},
    {'name': 'TerraClass',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'TerraClass\\TerraClass_legend.csv'),
    'tif_dir': ''},
    {'name': 'WSF',
    'legend_path': os.path.join(Map_Legend_Base_Dir, 'WSF\\WSF_legend.csv'),
    'tif_dir': os.path.join(Map_Data_Base_Dir, 'WSF_2019')}
]

Base_Result_Dir = r"./result"
# For method 1, based on co-occurrence matrix
CM_Result_Dir = os.path.join(Base_Result_Dir, "cm_result", REGION)

# For method 2, based on semantic similarity
STModel_Name = 'sentence-transformers/all-MiniLM-L12-v2'
#STModel_Name = 'sentence-transformers/all-mpnet-base-v2'
SS_Result_Dir = os.path.join(Base_Result_Dir, "ss_result", "Model_"+STModel_Name.split('/')[-1])