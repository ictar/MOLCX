import os
import time
import geopandas as gpd
from shapely.geometry import Polygon, MultiPolygon, GeometryCollection

def conver_kml_to_gpkg(input_path, ignore_exist=False):
    """
    Helper: Checks if input is KML. If so, converts to GPKG and returns the new path.
    If input is already GPKG, returns it as is.
    If ignore_exist is True, forces conversion even if GPKG exists.
    """
    base, ext = os.path.splitext(input_path)
    ext = ext.lower()

    if ext == '.gpkg':
        return input_path
    
    if ext == '.kml':
        gpkg_path = base + ".gpkg"
        
        # if the gpkg already exists and ignore_exist is False, skip conversion
        if os.path.exists(gpkg_path) and not ignore_exist:
            print(f"  [Cache] Found existing GPKG conversion: {gpkg_path}")
            return gpkg_path
        
        print(f"  [Convert] Converting KML to GPKG for performance: {gpkg_path} ...")
        t_conv = time.time()
        
        try:
            # try to use geopandas to read and save
            raw_gdf = gpd.read_file(input_path)
            raw_gdf.to_file(gpkg_path, driver="GPKG")
            print(f"  > Conversion finished in {time.time() - t_conv:.2f}s")
            return gpkg_path
        except Exception as e:
            print(f"  ! Error converting KML to GPKG: {e}")
            raise e
            
    raise ValueError(f"Unsupported grid file format: {ext}. Please use .kml or .gpkg")

def extract_polygons(geom):
    """
    Extracts only polygon features from a geometry.
    """
    if geom is None:
        return None
        
    # return Polygon or MultiPolygon as is
    if geom.geom_type in ['Polygon', 'MultiPolygon']:
        return geom
        
    # if it's a GeometryCollection, extract polygons
    if geom.geom_type == 'GeometryCollection':
        polys = []
        for g in geom.geoms:
            if g.geom_type in ['Polygon', 'MultiPolygon']:
                polys.append(g)
        
        if not polys:
            return None # no polygons found
        
        # if there is only one polygon, return it; if multiple, return as MultiPolygon
        if len(polys) == 1:
            return polys[0]
        else:
            return MultiPolygon(polys)
            
    # for other geometry types, return None
    return None 