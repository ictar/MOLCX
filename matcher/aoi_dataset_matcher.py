"""Matcher between bounding boxes of the TIF files and the specified coordinate range
"""
import os, sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
import time
import copy
import rasterio
import pandas as pd
from shapely.geometry import box, Polygon
from shapely.ops import unary_union
from rasterio.warp import transform_bounds
from pyproj import CRS, Transformer

from config import consts

def get_tif_bounding_box(tif_path):
    "Get the bounding box of a TIF file as a shapely Polygon."
    with rasterio.open(tif_path) as ds:
        bounds = ds.bounds
        tif_crs = ds.crs
        return box(bounds.left, bounds.bottom, bounds.right, bounds.top), tif_crs
 
def transform_to_crs(polygon, from_crs, to_crs):
    """Reproject a Shapely Polygon from one CRS to another CRS."""
    transformer = Transformer.from_crs(from_crs, to_crs, always_xy=True)
    transformed_coords = [transformer.transform(x, y) for x, y in polygon.exterior.coords]
    return Polygon(transformed_coords)
  
def calculate_coverage(intersection_polygon, region_polygon):
    """Calculate the percentage of coverage (intersection area / region area * 100)."""
    if not intersection_polygon.is_empty:
        intersection_area = intersection_polygon.area
        region_area = region_polygon.area
        coverage = (intersection_area / region_area) * 100
        return coverage
    return 0

def check_intersection(dir, coord_range, region_crs=consts.DEFAULT_CRS):
    """
    Check which TIF files in a directory intersect with a given coordinate range,
    considering potential CRS differences, and calculates percentage coverage.
    
    :param dir: Directory containing TIF files.
    :param coord_range: The coordinate range to check intersection with (tuple of (min_lon, min_lat, max_lon, max_lat)).
    :param region_crs: The CRS of the provided coordinate range (e.g., 'EPSG:4326').
    :return: A tuple of two lists: 
             - intersecting_tifs (list of tuples containing file name and coverage percentage)
             - non_intersecting_tifs (list of file names)
             - total_coverage (percentage of total coverage across all intersecting TIFs)
    """
    min_lon, min_lat, max_lon, max_lat = coord_range
    region_polygon = box(min_lon, min_lat, max_lon, max_lat)
    
    # Initialize lists to store results
    intersecting_tifs = []
    non_intersecting_tifs = []
    intersection_areas = []
    
    # Loop through all TIF files in the directory
    for root, dirs, files in os.walk(dir):
        for file in files:
            # FIX in 20241226: filename like '._n41_55_2010lc030.tif' not recognized as a supported file format
            if file.lower().endswith('.tif') and not file.startswith('.'):
                tif_path = os.path.join(root, file)
                tif_bbox, tif_crs = get_tif_bounding_box(tif_path)
                
                # Reproject the TIF bounding box to the region CRS, if different
                if tif_crs != region_crs:
                    tif_bbox = transform_to_crs(tif_bbox, tif_crs, region_crs)

                # Check for intersection with the region
                if tif_bbox.intersects(region_polygon):
                    intersection_polygon = tif_bbox.intersection(region_polygon)
                    coverage = calculate_coverage(intersection_polygon, region_polygon)
                    intersecting_tifs.append((tif_path, coverage))
                    # Add intersection polygon to the list of areas
                    intersection_areas.append(intersection_polygon)
                else:
                    non_intersecting_tifs.append(tif_path)
                    
    # Combine all intersection areas into a single unified polygon
    if intersection_areas:
        combined_intersection = unary_union(intersection_areas)
        total_coverage = calculate_coverage(combined_intersection, region_polygon)
    else:
        total_coverage = 0

    return intersecting_tifs, non_intersecting_tifs, total_coverage
   
def _gen_info():
    #(min_lon, min_lat, max_lon, max_lat)
    coord_ranges = {
        "Africa Static": (9.9, -0.1, 43.3, 18.1),
        "Africa Historical": (27, 3.5, 43.3, 16.3),
        "Siberia Static": (64.4, 51.3, 93.4, 75.7),
        "Siberia Historical": (64.8, 59.4, 87.4, 73.9),
    }
    for REGION in ['Siberia', 'Africa']:
        #"GHS_BU_R2023A"#
        MAPNAME = "WorldCover"
        YEARS = {
            #(2019, 2018): 'Static',
            (2019, 2020): 'Static',
            (2024, 2021): 'Historical',
        }
        for k, MAPTYPE in YEARS.items():
            YEAR, MAPYEAR = k
            yield (REGION, YEAR, MAPNAME, MAPTYPE, MAPYEAR, coord_ranges[f"{REGION} {MAPTYPE}"])

import yaml
def _gen_info_by_config(confpath, regions, mapnamelst):
    # load config
    config = {}
    with open(file=confpath, mode='r', encoding='utf-8') as f:
        config = yaml.load(stream=f.read(), Loader=yaml.FullLoader)
    #print(config)
    # get regions
    if regions.upper() in ("ALL", "*"):
        regions = config['AOI'].keys()
    else: regions = regions.split(";")
    mapnames = []
    if mapnamelst.upper() in ("ALL", "*"):
        mapnames = config["Maps"].keys()
    else: mapnames = mapnamelst.split(";")
    
    for mapname in mapnames:
        mapinfo = config['Maps'][mapname]
        yearsinfo = mapinfo.get('mapyears', {})
        for region in regions:
            years = {key: copy.deepcopy(value) for key, value in yearsinfo.get('ALL', {}).items()}
            years.update(yearsinfo.get(region, {}))
            for mapyear, year in years.items():
                maptype = config['Year'][year]
                cr = config['AOI'][region][maptype]
                coord_range = (cr['min_lon'], cr['min_lat'], cr['max_lon'], cr['max_lat']) #(min_lon, min_lat, max_lon, max_lat)
                yield (region, year, mapname, maptype, mapyear, coord_range)
                     
def main(argv):
    remove_non_intersect = False
    tif_base_path = r"S:\InPolimi\ResearchProjects\CCI_HRLC\Phase2\Processing_and_data_descriptions\Existing_products"
    if 1 == len(argv):
        iters = _gen_info()
    else:
        iters = _gen_info_by_config(argv[1], argv[2], argv[3])
        remove_non_intersect = True if len(argv)>4 and argv[4].upper() == 'TRUE' else remove_non_intersect
        tif_base_path = argv[5] if len(argv) > 5 else "."
        
    print("Tif Base Path:", tif_base_path)
    infos = []
    for REGION, YEAR, MAPNAME, MAPTYPE, MAPYEAR, COORDRANGE in iters:
        print(f"===== {MAPNAME} Matcher in {MAPYEAR} for {REGION} {MAPTYPE} in {YEAR}=====")
        tif_dir = os.path.join(tif_base_path, REGION, str(YEAR), f"{MAPNAME}_{MAPYEAR}")
        
        coord_range = COORDRANGE
        # let's play
        region_crs = CRS.from_string(consts.DEFAULT_CRS)
        intersecting_tifs, non_intersecting_tifs, total_coverage = check_intersection(tif_dir, coord_range, region_crs)

        infos.append({
            'region': REGION, 'year': YEAR, 'map_name': MAPNAME, 'map_year': MAPYEAR, 'map_type': MAPTYPE, 
            'intersecting_tifs_cnt': len(intersecting_tifs),
            'intersecting_tifs': intersecting_tifs,
            'non_intersecting_tifs_cnt': len(non_intersecting_tifs),
            'non_intersecting_tifs': non_intersecting_tifs,
            'total_coverage': total_coverage,
        })
        # show
        print("TIFs that intersect with the region and their coverage percentage:")
        for tif, coverage in intersecting_tifs:
            print(f"{os.path.basename(tif)}: {coverage:.4f}%")
        print("TIFs that do not intersect with the region:", non_intersecting_tifs)
        #print("TIFs that do intersect with the region:", intersecting_tifs)
        print(f"Total coverage of the region by all intersecting TIFs: {total_coverage:.6f}%")
        if remove_non_intersect:
            for f in non_intersecting_tifs: os.remove(f)
    # save
    stat_save_path = os.path.join(tif_base_path, f'aoi_dataset_matcher_result_{int(time.time())}.csv')
    pd.DataFrame(infos).to_csv(stat_save_path, index=False)
    print(f"The result is saved to {stat_save_path}!!")

if __name__ == '__main__':
    # python ./aoi_dataset_matcher.py {confpath} {region1,region2} {mapname} {remove_non_intersect} {tif_base_path}
    # python ./aoi_dataset_matcher.py {confpath} * * {remove_non_intersect} {tif_base_path}
    main(sys.argv)