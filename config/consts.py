import os
# Global default value
DEFAULT_CRS_EPSG_CODE = 4326
DEFAULT_CRS = f'EPSG:{DEFAULT_CRS_EPSG_CODE}'

# MOLCA legends
MOLCA_Label_Codes={'Shrubland':5, 'Grassland':7, 'Cropland':8, 'Built-up':13, 'Bareland':12, 'Permanent_ice_and_snow':16, 'Water':15, 'Wetland':9, 'Lichens_and_Mosses':11,'Forest':20, 'No data': 255}
MOLCA_Code_Labels={v: k for k, v in MOLCA_Label_Codes.items()}

ESACCI_PH2_Code_MOLCA_Labels = {
    10: 'Forest', 20: 'Forest', 30: 'Forest', 40: 'Forest',
    50: 'Shrubland', 60: 'Shrubland', 
    70: 'Grassland',
    80: 'Cropland',
    90: 'Wetland', 100: 'Wetland',
    110: 'Lichens_and_Mosses',
    120: 'Bareland',
    130: 'Built-up',
    140: 'Water', 141: 'Water', 142: 'Water',
    150: 'Permanent_ice_and_snow',
}


# MOLCA color table
MOLCA_Legend_Colormap = {5: (139, 69, 19, 255),    # Shrubland
    7: (50, 205, 50, 255),    # Grassland
    8: (255, 215, 0, 255),    # Cropland
    9: (70, 130, 180, 255),   # Wetland
    11: (169, 205, 169, 255),  # Lichens and Mosses
    12: (194, 178, 128, 255),  # Bareland
    13: (128, 128, 128, 255),  # Built-up
    15: (30, 144, 255, 255),   # Water
    16: (176, 196, 222, 255),  # Permanent ice and snow
    20: (0, 100, 0, 255),      # Forest
}
MOLCA_Labels_Colors = {
    'Forest': '#006400',
    'Shrubland': '#8b4513',
    'Grassland': '#32cd32',
    'Cropland': '#ffd700',
    'Wetland': '#4682b4',
    'Water': '#1e90ff',
    'Bareland': '#c2b280',
    'Built-up': '#808080',
    'Permanent ice and snow': '#b0c4de',
    'Lichens and mosses': '#a9cda9'
}
MOLCA_Legend_Colormap_rule_path = os.path.join(os.path.dirname(os.path.realpath(__file__)), "molca_color_rules.txt")

# No Data
DEFAULT_TARGET_NO_DATA = 255

# for paralle
NUM_WORKERS = 2 # not used by now
def set_number_of_workers(num):
    global NUM_WORKERS
    NUM_WORKERS = num

# supported parallel methods for MOLCX generation
METHOD_PARALLEL_DS_PER_TILE = "datasets_per_tile" # Traverse the tiles sequentially and process datasets in parallel for each tile.
METHOD_PARALLEL_TILES = "tiles" # Tiles are processed in parallel, and each tile processes datasets sequentially.
METHOD_PARALLEL_TILES_UTM = "tiles_utm" # Tiles are processed in parallel based on UTM zones, and each tile processes datasets sequentially.
METHOD_SERIAL = "serial" # Serial processing, no parallelism.


# default output settings
DEFAULT_CREATEOPT_GRASS = "COMPRESS=DEFLATE" # default: Export a raster map in "Deflate" compressed GeoTIFF format

# set log level
# if main process set LOG_LEVEL env, child processes/workers will use it
LOG_LEVEL = os.environ.get('MOLCX_LOG_LEVEL', 'INFO').strip().upper()

DEFAULT_RESOLUTION = 10