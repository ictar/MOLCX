# Global default value
DEFAULT_CRS_EPSG_CODE = 4326
DEFAULT_CRS = f'EPSG:{DEFAULT_CRS_EPSG_CODE}'

# MOLCA legends
MOLCA_Label_Codes={'Shrubland':5, 'Grassland':7, 'Cropland':8, 'Built-up':13, 'Bareland':12, 'Permanent_ice_and_snow':16, 'Water':15, 'Wetland':9, 'Lichens_and_mosses':11,'Forest':20, 'No data': 255}

# No Data
DEFAULT_TARGET_NO_DATA = 255

# for paralle
NUM_WORKERS = 2 # not used by now
def set_number_of_workers(num):
    global NUM_WORKERS
    NUM_WORKERS = num