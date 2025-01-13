import os
import yaml
import pathlib

Is_Config_Initiated = False
Map_Legend_Base_Dir = ''
REGION = ''
YEAR = 2019
Map_Data_Base_Dir = ''
Map_List = []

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