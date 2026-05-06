'''
 * @author QiongjieX
 * @email qiongjie.xu@polimi.it
 * @create date 2024-07-10 12:03:17
 * @modify date 2024-07-10 12:03:17
 * @desc matching between different dataset, with one as reference
'''
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
import glob
import time
import rasterio
import geopandas as gpd
import pandas as pd
import pyproj
from pathlib import Path
from shapely.ops import transform
from shapely.geometry import box
from pyproj import Transformer
from utils.timing import timing
from utils.file_iter import tif_file_iter
from utils.path import make_sure_dir_exist
from utils.vector_op import conver_kml_to_gpkg, extract_polygons
from utils.epsg import get_epsg_from_tileid
from config import consts
from shapely.validation import make_valid, explain_validity

def crs_transformation(df, dst_crs):
    #get unique values of EPSG
    unique_epsg=(df['crs'].unique())
    print(f"[CRS Transformation] Unique Epsg: {unique_epsg}")

    #create empty dataframe for storing values after crs transformation
    df_new=gpd.GeoDataFrame()

    #for every unique crs
    for a_epsg in unique_epsg:
        #get portion of the GeoDataFrame that has this crs as new GeoDataFrame
        a=df.loc[df['crs']==a_epsg]
        #set explicitly crs of new GeoDataFrame (to be sure that it is correct)
        a_scr_set=a.set_crs(a_epsg)
        #reproject it to destination crs
        a_repr=a_scr_set.to_crs(dst_crs)
        #drop crs column as it is not needed further on
        a_repr=a_repr.drop('crs', axis=1)
        #append the new GeoDataFrame to the empty one we created
        df_new=pd.concat([df_new, a_repr])
    
    return df_new

def gen_reprojected_gdf(bbox, src_crs, dst_crs, properties):
    """Transform the CRS of shapely.geometry.box from src_crs to dst_crs"""
    df = gpd.GeoDataFrame(properties, geometry=[bbox], crs=src_crs)
    df = df.to_crs(dst_crs)
    if not df[~df.is_valid].empty:
        print(f"Origin geom (crs={src_crs}, path={properties}): {bbox}\nTransformed geom: {df.geometry}")
    return df

def check_geom_validity(gdf):
    invalid = gdf[~gdf.is_valid]
    print("Number of invalid geometry:", invalid.shape[0])
    for _, row in invalid.iterrows():
        geom = row["geometry"]
        print(f"{row} Why it is invalid:", explain_validity(geom))

@timing
def classified_reference_matcher(clsfied_data_dir, ref_data_dir, dst_csv, dst_file=None, dst_crs=consts.DEFAULT_CRS, clsfied_column_name='CCI_location', geo_column_name='g_text', ref_column_name='Existing_data_location'):
    """Tile Matching between the classified data and the reference data, writen based on "CINECA_processing_and_data\\Static_products_processing\\MOLCA_only_Amazon\\Match_new_CCI_and_existing_data.py" in Phase 1. 

    Args:
        clsfied_data_dir (str): Directory where classified data (e.g., CCI data) are saved
        ref_data_dir (str): Directory where reference data (e.g., existing data) are saved
        dst_csv (str): path of the output csv file
        dst_file (str, optional): path of the output gpkg file if needed. None means that this file will not be generated. Defaults to None.
        dst_crs (str, optional): define what will be the destination crs of bounding box of the tiles because most of the dataset has different crs. Defaults to "EPSG:4326".
    """    
    print(f"[Config of classified_reference_matcher] clsfied_data_dir={clsfied_data_dir}; ref_data_dir={ref_data_dir};")

    # Create an empty geopandas DataFrame for reference
    ref_df = gpd.GeoDataFrame()

    #go through all tif files
    for info in tif_file_iter(clsfied_data_dir):
        # transform CRS directly here such that we can skip the CRS alignment later.
        reproj_gdf = gen_reprojected_gdf(info['geometry'], info['crs'], dst_crs, {clsfied_column_name:[info['path']]})
        # concat the reprojected gdf to reference dataset
        ref_df = pd.concat([ref_df, reproj_gdf], axis=0)
    
    if ref_df.empty:
        raise Exception(f"We cannot find any classified data in {clsfied_data_dir}, please check!")
    
    print(f"Current reference dataframe: {ref_df.head()}")
    check_geom_validity(ref_df)

    #Repeat the same for existing data
    ed_df = gpd.GeoDataFrame()
    #go through all tif files
    for info in tif_file_iter(ref_data_dir):
        #TOTEST transform CRS directly here such that we can skip the CRS alignment later.
        try:
            reproj_gdf = gen_reprojected_gdf(info['geometry'], info['crs'], dst_crs, {ref_column_name:[info['path']], 'layer':[info['layer']]})
            ed_df = pd.concat([ed_df, reproj_gdf], axis=0)
        except Exception as e:
            print(f"Error in processing {info}, dst_crs is {dst_crs}: {e}")
            raise e
    
    #print(ed_df)
    check_geom_validity(ed_df)
    
    # Intersect df1 and df2 to obtain matching tiles
    match_df = gpd.overlay(ref_df, ed_df, how='intersection')

    #store final DataFrame
    if dst_csv:
        make_sure_dir_exist(dst_csv, is_file=True)             
        match_df.drop([geo_column_name], axis=1).to_csv(dst_csv, index=False)
    if dst_file:
        make_sure_dir_exist(dst_file, is_file=True)
        match_df.to_file(dst_file, layer=dst_file.split("/")[-1][0:-5], driver="GPKG")
    return match_df


@timing
def tiles_reference_matcher(tiles_geojson, ref_data_dir, dst_csv, dst_file=None, dst_crs=consts.DEFAULT_CRS,geo_column_name='geometry', ref_column_name='Existing_data_location'):
    """Tile Matching between the geodataframe which specifies the regions, and the reference data. 

    Args:
        tiles_geojson (str): Geojson file that specifies the dest regions
        ref_data_dir (str): Directory where reference data (e.g., existing data) are saved
        dst_csv (str): path of the output csv file
        dst_file (str, optional): path of the output gpkg file if needed. None means that this file will not be generated. Defaults to None.
        dst_crs (str, optional): define what will be the destination crs of bounding box of the tiles because most of the dataset has different crs. Defaults to "EPSG:4326".
    """    
    print(f"[Config of classified_reference_matcher] tiles_geojson={tiles_geojson}; ref_data_dir={ref_data_dir};")
      
    # load tiles
    tiles_gdf = gpd.read_file(tiles_geojson)
    tiles_gdf = tiles_gdf.set_geometry(geo_column_name)
    #print(df1.loc[0])
    # crs transoformation
    tiles_gdf = tiles_gdf.to_crs(dst_crs)
    #print(tiles_gdf)
    print(f"There are {tiles_gdf.shape[0]} tiles.")
    #Repeat the same for existing data
    df2_list = []
    #go through all tif files
    for info in tif_file_iter(ref_data_dir):
        #raster crs is dictionary so we just want value in form of string/list
        crs_val=list((info['crs']).to_dict().values())[0]
        #crs_val = f"epsg:{info['crs'].to_epsg()}"
        if info['layer'] == 'GHS_BU_R2023A_2018': # by now, don't know how to handle this layer, skip it.
            continue
        #append raster path, bounding box and crs info in the df1 GeoDataFrame
        df2_list.append({ref_column_name:info['path'], geo_column_name:info['geometry'], 'crs':crs_val, 'layer':info['layer']})
    
    df2 = gpd.GeoDataFrame(df2_list, columns=[ref_column_name, geo_column_name, 'crs', 'layer'])
    df2 = df2.set_geometry(geo_column_name)
    # crs transoformation
    df2_wgs84 = crs_transformation(df2, dst_crs)
    #print("=====>", df2.columns, '====>', df2_wgs84.columns)
    df2_wgs84=df2_wgs84.set_geometry(geo_column_name)

    print(df2_wgs84)

    #get spatial join of the two dataframe bounding boxes of reference and classsified tiles bounding boxes
    # Fix in 20240828: `op` is depreciated, use `predicate` instead
    res_intersection = gpd.sjoin(tiles_gdf, df2_wgs84, how='inner', predicate='intersects')
    #reindex new GeoDataFrame of spatial joins
    #print(res_intersection.index)
    res_intersection=res_intersection.reset_index(drop=True)
    #convert new GeoDataFrame into pandas DataFrame
    df3=pd.DataFrame(res_intersection)
    #drop unecessary columns
    print(df3.columns)
    df_final=df3.drop(['index_right'], axis=1)
    res_intersection=res_intersection.set_crs(epsg=consts.DEFAULT_CRS_EPSG_CODE, inplace=True)
    #store final DataFrame
    if dst_csv:
        make_sure_dir_exist(dst_csv, is_file=True)             
        df_final.to_csv(dst_csv)
    if dst_file:
        make_sure_dir_exist(dst_file, is_file=True)
        res_intersection.to_file(dst_file, layer=dst_file.split("/")[-1][0:-5], driver="GPKG")
    return df_final


@timing
def s2_grid_reference_matcher(s2_grid_path, ref_data_dir, dst_csv, dst_gpkg=None, geo_column_name='geometry', origin_tile_id_column='Name', new_tile_id_column='Tile_ID', ref_column_name='Existing_data_location', tile_resolution=consts.DEFAULT_RESOLUTION):
    """
    Matches Sentinel-2 Tiles (defined in a Grid file) with Reference Data (Raster files).
    It first ensures the Grid is in GeoPackage format for performance, then performs
    a spatial intersection in EPSG:4326 to handle multi-zone UTM data.
    
    Args:
        s2_grid_path (str): Path to the S2 Grid KML or existing GPKG file.
        ref_data_dir (str): Directory where reference GeoTIFFs are stored.
        dst_csv (str): Path to save the output CSV (Master Lookup Table).
        dst_gpkg (str, optional): Path to save a visualization GPKG of the matches.
        geo_column_name (str, optional): The column name in the Grid file containing geometries (e.g., 'geometry').
        origin_tile_id_column (str): The column name in the Grid file containing Tile ID (e.g., 'Name').
        new_tile_id_column (str): The column name in the output DataFrame for the new Tile ID.
        ref_column_name (str, optional): The column name for reference data paths in the output (e.g., 'Existing_data_location').
        tile_resolution(int, optional): The resolution used for each tile
    
    Returns:
        pd.DataFrame: The matching result table.
    """
    print(f"\n[s2_grid_reference_matcher] Process started.")
    print(f"  > Grid Input: {s2_grid_path}")
    print(f"  > Reference Dir: {ref_data_dir}")
    print(f"  > Tile Target Resolution: {tile_resolution}")
    
    dest_crs = "EPSG:4326"

    # --- 1. KML to GPKG Conversion (Optimization Step) ---
    s2_source_path = conver_kml_to_gpkg(s2_grid_path, ignore_exist=False)
    
    # --- 2. Load Sentinel-2 Tiles ---
    print(f"  - Loading S2 Grid from {s2_source_path}...")
    t0 = time.time()
    
    # read the S2 grid
    tiles_gdf = gpd.read_file(s2_source_path)
    
    # check if tile_id_column exists
    if origin_tile_id_column not in tiles_gdf.columns:
        raise ValueError(f"Column '{origin_tile_id_column}' not found in grid file. Columns are: {tiles_gdf.columns.tolist()}")
    
    # Only keep ID and Geometry, rename ID column to keep consistency
    tiles_gdf = tiles_gdf[[origin_tile_id_column, geo_column_name]].rename(columns={origin_tile_id_column: new_tile_id_column})
    
    # Ensure it's EPSG:4326 (WGS84), which is our unified coordinate system for cross-zone matching
    if tiles_gdf.crs is None or not tiles_gdf.crs.is_geographic:
        print(f"  - Converting Tiles to {dest_crs} for matching...")
        tiles_gdf = tiles_gdf.to_crs(dest_crs)
        
    print(f"  > Loaded {len(tiles_gdf)} tiles in {time.time() - t0:.2f}s.")

    # --- 3. Scan and Index Reference Data ---
    print("  - Scanning Reference Data (GeoTIFFs)...")
    t0 = time.time()
    
    ref_gdf = _scan_raster_dir_to_gdf(ref_data_dir, label_col=ref_column_name, geom_col=geo_column_name, dest_crs=dest_crs)
    
    if ref_gdf.empty:
        raise ValueError(f"No reference data found in {ref_data_dir}")
        
    check_geom_validity(ref_gdf)
        
    print(f"  > Indexed {len(ref_gdf)} reference files in {time.time() - t0:.2f}s.")

    # --- 4. Spatial Intersection (The Matching Core) ---
    print("  - Performing Spatial Join (Intersecting)...")
    t0 = time.time()
    
    matched_gdf = gpd.sjoin(tiles_gdf, ref_gdf, how="inner", predicate="intersects")
    matched_gdf = matched_gdf.set_geometry(geo_column_name)
    
    print(f"  > Intersection complete. Found {len(matched_gdf)} matches in {time.time() - t0:.2f}s.")

    # --- 5. Export Results ---
    # set crs (UTM) column for each tile id
    matched_gdf['tile_crs'] = matched_gdf[new_tile_id_column].apply(lambda x: f"EPSG:{get_epsg_from_tileid(x)}")
    matched_gdf['tile_resolution'] = tile_resolution
    # only store necessary columns
    if dst_csv:
        # only store necessary columns
        make_sure_dir_exist(dst_csv, is_file=True)             
        matched_gdf[[new_tile_id_column, ref_column_name, 'layer', 'tile_crs', 'tile_resolution']].to_csv(dst_csv, index=False)
    if dst_gpkg:
        make_sure_dir_exist(dst_gpkg, is_file=True)
        if matched_gdf.crs is None:
            matched_gdf = matched_gdf.to_crs(dest_crs)
        print(f"matched_gdf columns: {matched_gdf.columns}\nboundings: {matched_gdf.total_bounds}\ncrs: {matched_gdf.crs}")
        # clear geometry, only keep the polygon
        matched_gdf['geometry'] = matched_gdf.geometry.apply(extract_polygons)
        matched_gdf = matched_gdf.dropna(subset=['geometry'])
        matched_gdf.to_file(dst_gpkg, layer=Path(dst_gpkg).stem, driver="GPKG")
        #matched_gdf.to_file(dst_gpkg.replace(".gpkg", ".geojson"), driver="GeoJSON")
    return matched_gdf


def _scan_raster_dir_to_gdf(directory, label_col, geom_col, dest_crs="EPSG:4326"):
    """
    Helper: Recursively finds TIFs, extracts BBox, transforms to dest_crs (default: EPSG:4326), 
    and returns a GeoDataFrame.
    """
    data_list = []
    target_crs = pyproj.CRS(dest_crs)
    #go through all tif files
    for info in tif_file_iter(directory):
        fpath = info['path']
        try:
            # 1. get bounds and contruct polygon
            bbox_poly = info['geometry']  # box(bounds.left, bounds.bottom, bounds.right, bounds.top)
            src_crs = info['crs'] # raster.crs
            
            # 2. align crs if needed
            if src_crs != target_crs:
                project = pyproj.Transformer.from_crs(src_crs, target_crs, always_xy=True).transform
                bbox_poly_aligned = transform(project, bbox_poly)
            else:
                bbox_poly_aligned = bbox_poly
                
            data_list.append({
                label_col: os.path.abspath(fpath),
                geom_col: bbox_poly_aligned,
                "layer": info['layer']
            })
                
        except Exception as e:
            print(f"  ! Error: Process file {os.path.basename(fpath)}: {e}")
            raise e
            

    if not data_list:
        return gpd.GeoDataFrame()

    gdf = gpd.GeoDataFrame(data_list, crs=dest_crs)
    gdf = gdf.set_geometry(geom_col)
    
    return gdf