cd "/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/usecases"
export GISDBASE=/Users/qiong/grassdata
export LOCATION_NAME=MOLCX_Cycle1
export MAPSET=PERMANENT

# Historical, year = 2000
#python molca_cycle1_tiles.py --config_paths "/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/usecases/preprocessing_steps.yaml" "/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/usecases/molca_config/Siberia/local/molca_cycle1_tiles_siberia_2000_utm_config_macos.yaml"

# Historical, year = 2010
#python molca_cycle1_tiles.py --config_paths "/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/usecases/preprocessing_steps.yaml" "/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/usecases/molca_config/Siberia/local/molca_cycle1_tiles_siberia_2010_utm_config_macos.yaml"

# Historical, year = 2015
#python molca_cycle1_tiles.py --config_paths "/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/usecases/preprocessing_steps.yaml" "/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/usecases/molca_config/Siberia/local/molca_cycle1_tiles_siberia_2015_utm_config_macos.yaml"

# Historical, year = 2024
#python molca_cycle1_tiles.py --config_paths "/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/usecases/preprocessing_steps.yaml" "/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/usecases/molca_config/Siberia/local/molca_cycle1_tiles_siberia_2024_utm_config_macos.yaml"

# Static, year = 2019
python molca_cycle1_tiles.py --config_paths "/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/usecases/preprocessing_steps.yaml" "/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/usecases/molca_config/Siberia/local/molca_cycle1_tiles_siberia_2019_utm_config_macos.yaml"
