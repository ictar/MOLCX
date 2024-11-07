
import rasterio
import os
from shapely.geometry import box

def tif_file_iter(dir):
    #go through all directories, subdirectiories and files
    for dir, _, files in os.walk(dir):
        #layer = dir.split("/")[-1] # in windows, folders are seperated by \
        layer = os.path.basename(os.path.normpath(dir))
        #for get filenames
        for fname in files:
            #if filenames end with .tif perform following
            if fname.endswith(".tif"):
                #get path to the tile
                raster_path=os.path.join(dir, fname)
                #open raster tile with rasterio by passing the path
                raster =rasterio.open(raster_path)
                #get bounds of raster tile
                bounds=raster.bounds
                #construct bounding box from bounds
                gpd_box= box(bounds[0], bounds[1], bounds[2], bounds[3])
                
                yield {"path": raster_path, "geometry": gpd_box, 'crs': raster.crs, 'layer': layer}
