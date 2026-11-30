############ Based on Grass GIS ############
import grass.script as gs
import grass.script.array as garray
import subprocess
import os, shutil, sys
import tempfile
import numpy as np
from colorama import Fore, Style
from pathlib import Path

from osgeo import gdal

gdal.UseExceptions()

class RasterEmptyError(ValueError):
    """Raised when the reprojected raster has no spatial overlap or contains only NoData/NaN values."""
    pass

def is_north_up(raster_path):
    """
    Check if a raster file is North-up (no rotation or flipping).
    
    Arguments:
        raster_path (str): Path to the raster file.
    
    Returns:
        bool: True if the raster is North-up, False otherwise.
    """
    dataset = gdal.Open(raster_path)
    if dataset is None:
        raise FileNotFoundError(f"Cannot open file: {raster_path}")
    
    # Obtain the affine transformation matrix
    geotransform = dataset.GetGeoTransform()
    if not geotransform:
        raise ValueError(f"Cannot get GeoTransform information: {raster_path}")
    
    # The geotransform tuple contains:
    # geotransform = (top_left_x, pixel_width, rotation_x, top_left_y, rotation_y, pixel_height)
    _, pixel_width, rotation_x, _, rotation_y, pixel_height = geotransform

    # Two conditions for North-up:
    # 1. No rotation: rotation_x and rotation_y are 0.
    # 2. Pixel height is negative (top-left Y is downward).
    is_north_up = rotation_x == 0 and rotation_y == 0 and pixel_height < 0
    
    return is_north_up

def fix_to_north_up(input_raster, output_raster):
    """
    Use gdalwarp to fix a raster to be North-up.
    """
    cmd = [
        "gdalwarp", 
        "-co", "COMPRESS=LZW", 
        input_raster, 
        output_raster
    ]
    subprocess.run(cmd, check=True)
    print(f"{input_raster} now is North-up, the corrected version is {output_raster}.")


def reproject_raster(input_path, output_path, target_srs="EPSG:4326"):
    """
    Reproject a raster file to a target spatial reference system.

    Arguments:
        input_path (str): Path to the input raster file.
        output_path (str): Path to the output raster file.
        target_srs (str): Target spatial reference system (default is "EPSG:4326").
    """
    cmd = [
        "gdalwarp", 
        "-t_srs", target_srs, 
        input_path, 
        output_path
    ]
    subprocess.run(cmd, check=True)
    print(f"{input_path} now is reprojected to {target_srs}, the corrected version is {input_path}.")

# Import a specific band from a multi-band TIFF file into GRASS GIS
def import_tif_to_grass(input_tif, output_map, band=1, overwrite=True):
    """
    Import a specific band from a multi-band TIFF file into GRASS GIS.
    
    Parameters:
        input_tif (str): Path to the input TIFF file.
        output_map (str): Name of the output GRASS raster map.
        band (int): The band number to import (default: 1).
    """
    gs.run_command('r.import', input=input_tif, output=output_map, band=band, overwrite=overwrite)
    print(f"Imported band {band} from {input_tif} as {output_map}")
    
def check_raster_region_overlap(raster_path, band=1):
    """
    Check if the input raster overlaps with the current GRASS computational region
    and contains at least some valid (non-NoData) data within the overlap area.
    """
    try:
        import rasterio
        from shapely.geometry import box, Polygon
        from pyproj import CRS, Transformer
        
        # 1. Get current GRASS region bounds
        reg = gs.region()
        reg_box = box(reg['w'], reg['s'], reg['e'], reg['n'])
        
        # 2. Get the CRS of the current GRASS location
        wkt_str = gs.read_command('g.proj', flags='w')
        if not wkt_str:
            return True
        grass_crs = CRS.from_wkt(wkt_str)
        
        # 3. Get input raster bounding box, CRS, and NoData value
        with rasterio.open(raster_path) as src:
            raster_bounds = src.bounds
            raster_crs = src.crs
            nodata_val = src.nodata
            
            # 4. Transform GRASS region box to input raster CRS
            transformer = Transformer.from_crs(grass_crs, raster_crs, always_xy=True)
            
            # Reproject 4 corners of GRASS region to raster CRS
            coords = [
                (reg['w'], reg['s']),
                (reg['e'], reg['s']),
                (reg['e'], reg['n']),
                (reg['w'], reg['n'])
            ]
            transformed_coords = [transformer.transform(x, y) for x, y in coords]
            if not all(np.isfinite(x) and np.isfinite(y) for x, y in transformed_coords):
                return False
                
            reg_poly_raster = Polygon(transformed_coords)
            
            # 5. Check if they intersect spatially
            raster_box = box(raster_bounds.left, raster_bounds.bottom, raster_bounds.right, raster_bounds.top)
            intersection = reg_poly_raster.intersection(raster_box)
            
            if intersection.is_empty:
                return False
                
            # 6. Read data from the intersection window and check for valid values
            int_minx, int_miny, int_maxx, int_maxy = intersection.bounds
            
            # Convert bounds to pixel window
            try:
                window = rasterio.windows.from_bounds(
                    int_minx, int_miny, int_maxx, int_maxy, src.transform
                )
                
                # Round the window to integers and clamp to raster dimensions
                row_off = int(round(window.row_off))
                col_off = int(round(window.col_off))
                height = int(round(window.height))
                width = int(round(window.width))
                window = rasterio.windows.Window(col_off, row_off, width, height)
                
                full_window = rasterio.windows.Window(0, 0, src.width, src.height)
                window = window.intersection(full_window)
            except Exception:
                return False
            
            if window.width <= 0 or window.height <= 0:
                return False
                
            # Read the data for the specific band in this window
            band_to_read = band if band <= src.count else 1
            data = src.read(band_to_read, window=window)
            
            # Check if there is any valid data in the array
            if nodata_val is not None:
                if np.isnan(nodata_val):
                    valid_mask = ~np.isnan(data)
                else:
                    valid_mask = (data != nodata_val)
            else:
                valid_mask = np.ones(data.shape, dtype=bool)
                
            # Also exclude NaN values for float types
            if np.issubdtype(data.dtype, np.floating):
                valid_mask = valid_mask & (~np.isnan(data))
                
            has_valid_data = np.any(valid_mask)
            return has_valid_data
            
    except Exception as e:
        print(f"[DEBUG] check_raster_region_overlap failed: {e}. Fallback to import.")
        return True

def safe_import_tif_to_grass(input_tif, output_map, band=1, overwrite=True, extent="input", resolution="estimated"):
    """
    Safely import a raster into GRASS GIS.
        Fixes potential flipping/rotation issues using gdalwarp if necessary.
    
    Parameters:
        input_tif (str): Path to the input TIFF file.
        output_map (str): Name of the output GRASS raster map.
        band (int): The band number to import (default: 1).
    """
    with tempfile.TemporaryDirectory() as temp_dir: # FIX in 20251024: temp_dir is not clear so the space of hardisk is used up
        if not is_north_up(input_tif):
            print(Fore.RED + f"{input_tif} is not North-up, need to fix!" + Style.RESET_ALL)
            corrected_path = os.path.join(temp_dir, f"{Path(input_tif).stem}_corrected.tif")
            fix_to_north_up(input_tif, corrected_path)
        else:
            corrected_path = input_tif
            
        if extent == "region" and not check_raster_region_overlap(corrected_path, band=band):
            raise RasterEmptyError(f"The reprojected raster <{output_map}> is empty (no overlap or only NoData with current region).")
        
        try:
            gs.run_command('r.import', input=corrected_path, output=output_map, band=band, overwrite=overwrite, extent=extent, resolution=resolution)
        except Exception as e:
            print(Fore.RED + f"Try to import fail, with error: {e}. Thus we need to reproject and import again" + Style.RESET_ALL)
            current_corrected_path = corrected_path
            corrected_path = os.path.join(temp_dir, f"{Path(current_corrected_path).stem}_reproj.tif")
            reproject_raster(current_corrected_path, corrected_path, target_srs="EPSG:4326")
            # Note in 20260113: for `r.import`, If the coordinate reference system (CRS) of the input does not match the CRS of the project, the input is reprojected into the current project (previously called location). Therefore, even we have reprojected the raster to EPSG:4326, it is still necessary to use `r.import` to reproject it again to match the current location CRS.
            gs.run_command('r.import', input=corrected_path, output=output_map, band=band, overwrite=overwrite, extent=extent,resolution=resolution)
            
        print(f"Imported band {band} from {input_tif} as {output_map}")
    

def extract_band_from_grass(raster_map):
    """
    Extract raster data as a NumPy array along with its NoData value directly using GRASS GIS API.

    Parameters:
        raster_map (str): Name of the GRASS raster map to extract.

    Returns:
        numpy.ndarray: The extracted raster data as a NumPy array.
        float or None: The NoData value associated with the raster (None if not defined).
    """
    # Load the raster map as a GRASS GIS array
    raster = garray.array()
    raster.read(raster_map)

    # Convert to NumPy array (no modifications)
    data = raster[:]

    # Get NoData value
    nodata_value = raster.null_value

    return data, nodata_value


# --------------------------- Alignment Functions ---------------------------
# Align CRS
def align_crs(map1, map2):
    """使用 r.proj 工具将 map2 的 CRS 转换为 map1 的 CRS

    Usage: align_crs("map1_grass", "map2_grass")
    """
    gs.run_command('r.proj', input=map2, location=map1)
    print(f"Aligned CRS of {map2} to {map1}")

# Align Resolution
def align_resolution(map1, map2, map2_output):
    """通过 r.resample 将 map2_grass 的分辨率调整为与 map1_grass 相同：
    Usage: align_resolution("map1_grass", "map2_grass")
    """
    # 获取 map1 的分辨率（假设 map1 已经按所需分辨率对齐）
    resolution = gs.parse_command('r.info', map=map1)['res']

    # 使用 r.resample 工具调整 map2 的分辨率
    gs.run_command('r.resample', input=map2, output=map2_output, resolution=resolution)
    print(f"Aligned resolution of {map2} to {map1} with result name {map2_output}")

# Align Extent
def align_extent(map1, map2, map2_output):
    # 获取 map1 的范围
    gs.run_command('r.region', raster=map1)

    # 使用 r.resample 工具将 map2 的范围调整为 map1 的范围
    gs.run_command('r.resample', input=map2, output=map2_output)
    print(f"Aligned extent of {map2} to {map1} with result name {map2_output}")

# align two tiles to the same CRS, resolution and extent
def align_tiles(tile1_path, tile2_path, tile1_band=1, tile2_band=1):
    # import tiffs
    imported_tile1 = Path(tile1_path).stem + f"_band{tile1_band}_grass"
    imported_tile2 = Path(tile2_path).stem + f"_band{tile2_band}_grass"
    import_tif_to_grass(tile1_path, imported_tile1, tile1_band)
    import_tif_to_grass(tile2_path, imported_tile2, tile2_band)
    # align crs
    align_crs(imported_tile1, imported_tile2)
    # align resolution
    aligned_tile2 = imported_tile2 + "_aligned"
    align_resolution(imported_tile1, imported_tile2, aligned_tile2)
    # align extent
    align_extent_tile2 = aligned_tile2 + "_extent"
    align_extent(imported_tile1, aligned_tile2, align_extent_tile2)
    # load data
    map1_array, nodata1 = extract_band_from_grass(imported_tile1)
    map2_array, nodata2 = extract_band_from_grass(align_extent_tile2)
    return map1_array, map2_array, nodata1, nodata2

# --------------------------- Sampling Functions ---------------------------
# get sample values from raster layer for points in geojson file
def sample_raster(geojson_file, raster_layer, output_csv, sample_method="average"):
    gs.run_command('r.sample', input=raster_layer, points=geojson_file, output=output_csv, method=sample_method)
    

# --------------------------- Context Manager for Temporary GRASS Region ---------------------------
import grass.script.setup as gsetup
from contextlib import contextmanager

@contextmanager
def grass_temp_region():
    """
    Use temporary GRASS GIS region context manager.
    Automatically sets a temporary region on enter and deletes it on exit.
    """
    # store the current region settings and installs an atexit
    # handler to recover the current region on script termination
    gisbase, location_name, mapset = os.environ.get('GISDBASE'), os.environ.get('LOCATION_NAME', 'MOLCX'), os.environ.get('MAPSET', 'PERMANENT')
    #print(f"Initial Grass Env: gisbase={gisbase} | location_name={location_name} | mapset={mapset}")
    gsetup.init(gisbase, location_name, mapset)
    gs.use_temp_region()  # Set a temporary region
    try:
        yield
    finally:
        # after making operations using the temporary region,
        # to unset the temporary WIND_OVERRIDE file and remove any 
        # region named by it, it is possible to use del_temp_region
        gs.del_temp_region()  # clean temporal region

@contextmanager
def grass_dynamic_location(tile_id, epsg_code, cleanup=True):
    """
    Create a temporary GRASS GIS Location for each Tile.
    Initialized based on epsg_code to ensure processing in native projection.
    """
    # 1. get system GRASS environment variables
    global_gisbase, global_location_name = os.environ.get('GISDBASE'), os.environ.get('LOCATION_NAME', 'MOLCX')
    
    if not global_gisbase:
        raise EnvironmentError("GISDBASE environment variable is not set. Please set it before running.")

    # 2. create a unique location directory for the tile
    location_name = f"{global_location_name}_Tile_{tile_id}"
    mapset_name = "PERMANENT"
    location_path = os.path.join(global_gisbase, location_name)
    #print(f"Creating GRASS Location: {location_name} at {location_path} with EPSG:{epsg_code}")
    
    created = False
    session = None
    try:
        # 3. Define projection (core step)
        # Extracting the EPSG code number (For example, from "EPSG:32632" extract "32632")
        epsg_num = str(epsg_code).split(':')[-1]
        
        # Create location for this tile
        try:
            if not os.path.exists(location_path):
                create_grass_location_cross_platform(location_path, epsg_num)
                created = True
           
        except Exception as e:
            # If EPSG definition fails, try to use WKT or fallback, here we assume EPSG is valid
            print(f"{Fore.RED}Failed to create location for EPSG:{epsg_num}. Error: {e}{Style.RESET_ALL}")
            raise

        # 4. Initialize GRASS session in the new location
        session = gsetup.init(global_gisbase, location=location_name, mapset=mapset_name)
        
        yield  # return to the caller for processing within this location

    finally:
        # 5. clear up: finish the GRASS session and delete the temporary location directory
        try:
            if session: session.finish() # close the GRASS session
            if cleanup and created:
                shutil.rmtree(location_path, ignore_errors=True) # delete the temporary location directory
            else:
                print(f"{Fore.YELLOW}Warning: Temporary GRASS Location {location_name} at {location_path} not deleted (cleanup={cleanup}).{Style.RESET_ALL}")
        except Exception as e:
            print(f"{Fore.YELLOW}Warning: Failed to cleanup temp dir {location_path}: {e}{Style.RESET_ALL}")

def create_grass_location_cross_platform(location_path, epsg_code):
    """
    Create a GRASS GIS Location at the specified path with the given EPSG code.
    This function works across different operating systems.
    
    Parameters:
        location_path (str): Path where the GRASS Location will be created.
        epsg_code (str): EPSG code for the coordinate reference system.
    """
    # 1. Define the command based on the operating system
    cmd_name = "grass"
    # 2. Locate the GRASS executable
    grass_executable = shutil.which(cmd_name)
    if grass_executable is None and sys.platform.startswith("win"):
        grass_executable = shutil.which("grass.bat")
    if grass_executable is None:
        raise FileNotFoundError(f"{cmd_name} executable not found in PATH.")
    print(f"[DEBUG]Using GRASS executable at: {grass_executable}")
    # 3. Define the parameters for creating the location
    cmd = [
        grass_executable,
        "-c", f"EPSG:{epsg_code}",
        "-e", location_path # -e: exit after creation of project or mapset. Only with -c flag
    ]
    try:
        if not os.path.exists(location_path):
            subprocess.run(cmd, check=True, capture_output=True, text=True)
            print(f"Created GRASS Location at {location_path} with EPSG:{epsg_code}")
        else:
            print(f"GRASS Location already exists at {location_path}")
    except subprocess.CalledProcessError as e:
        # exit status 120 = the grass launcher (Python) failed to flush stdout/stderr at exit,
        # typically disk quota exceeded / filesystem full / I/O error
        print(f"{Fore.RED}Failed to create location for EPSG:{epsg_code}. "
              f"Exit status {e.returncode}.\n--- stdout ---\n{e.stdout}\n--- stderr ---\n{e.stderr}{Style.RESET_ALL}")
        if os.path.exists(location_path):
            shutil.rmtree(location_path, ignore_errors=True)  # remove half-created location so a rerun is not skipped
        raise
    except Exception as e:
        print(f"{Fore.RED}Failed to create location for EPSG:{epsg_code}. Error: {e}{Style.RESET_ALL}")
        raise
# --------------------------- Remove Options ---------------------------
def remove_rasters(rasters):
    """Delete rasters in GRASS GIS"""
    try:
        if rasters:
            gs.run_command("g.remove", type="raster", name=",".join(rasters), flags="f")
    except Exception as e:
        print(f"Delete rasters ({rasters}) error: {e}")
        return False
    return True

def remove_group_and_rasters(group_name, subgroup_name=None, remove_rasters=True):
    """
    Delete specified group and optionally its rasters in GRASS GIS.
    
    Parameters:
        group_name (str): group name to delete
        subgroup_name (str): subgroup name to delete (if any)
        remove_rasters (bool): if True, also delete the rasters in the group
    """
    try:
        # get the list of rasters in the group
        if subgroup_name:
            info = gs.parse_command("i.group", flags="lg", group=group_name, subgroup=subgroup_name)
        else:
            info = gs.parse_command("i.group", flags="lg", group=group_name)
        
        rasters = list(info.keys())
        
        # delete group but the rasters still exist
        gs.run_command("g.remove", flags="f", type="group", name=group_name)

        # delete rasters
        if remove_rasters and rasters:
            gs.run_command("g.remove", type="raster", name=",".join(rasters), flags="f")

    except Exception as e:
        print(f"Delete group ({group_name}) and rasters error: {e}")
        return False
    return True

# --------------------------- Raster Info Options ---------------------------
def get_raster_auto_dtype(mapname):
    """ Get the data type of a raster map in GRASS GIS and return the appropriate numpy dtype for garray.array. Refer to https://grass.osgeo.org/grass-stable/manuals/rasterintro.html
    """
    info = gs.parse_command("r.info", flags="g", map=mapname)
    rast_type = info["datatype"]

    if rast_type == "CELL":
        return np.int32
    elif rast_type == "FCELL":
        return np.single
    elif rast_type == "DCELL":
        return np.double
    
    print(f"Unknown raster type: {rast_type} for raster {mapname}, default to np.double")
    return np.double

def count_valid_pixels(raster_map, target_no_data=None):
    """ Count the number of valid pixels (not NoData) in a raster map in GRASS GIS.
    """
    info = gs.parse_command("r.stats", input=raster_map, flags="nc", sep="comma")
    # the output is like: {"value,count":None}
    valid_pixels = sum(int(line.split(",")[1]) for line in info.keys() if (target_no_data is None or line.split(",")[0].strip() != str(target_no_data)))
    return valid_pixels


# --------------------------- Export Options ---------------------------
def export_raster_from_grassdb(raster_map, out_path, target_no_data, color_rule_file=None, createopt=None):
    if color_rule_file:
        # set color
        gs.run_command('r.colors', map=raster_map, rules=color_rule_file, flags='r')
    # export
    if createopt:
        gs.run_command("r.out.gdal", input=raster_map, output=out_path, nodata=target_no_data, overwrite=True, flags='f', createopt=createopt)
    else:
        gs.run_command("r.out.gdal", input=raster_map, output=out_path, nodata=target_no_data, overwrite=True, flags='f')