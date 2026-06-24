import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

from pathlib import Path

import grass.script as gs
from utils.raster_grass import safe_import_tif_to_grass, RasterEmptyError
        
from preprocessors.decorator import register_preprocessing_step

@register_preprocessing_step("import_grass")
def import_grass(ins, **params):
    """Import and reprojection. Prior to importing data into the GRASS GIS database, its default CRS was set to WGS84 CRS. Then, the datasets were imported and automatically reprojected if their source CRS was not WGS84."""
    prefix = params['prefix']
    region = params['region']
    band = params.get('band', 1)
    setnull = params.get('setnull', None)
    reclassify_params = params.get('reclassify', None)
    year = int(params['year'])
    outs = []
    # sort it to keep the orders consistent
    ins = sorted(ins)
    for i, inp in enumerate(ins):
        outp=f"{prefix}_{i}"
        print(f"[DEBUG] import {inp} to grass as {outp}")
        #set the region according to the reference data. Note that we should set align here to make sure the imported map align with current region in terms of pixel
        # Update in 20260113: support both str and dict for region. Currently, str means raster name; dict means region parameters and it is used for vector region setting
        if isinstance(region, str):
            gs.run_command("g.region", raster=region, align=region)
        elif isinstance(region, dict):
            gs.run_command("g.region", **region)
        #import data 
        # it is necessary to use exception pass here because in some cases raster is empty (only nan values). This happens for GHS raster and GSW because sometimes they show only class of interest with valid number and all the other classes with nan. Therefore we can fix this by creating new raster with 0 (which is value for other classes)
        try:
            # Note that we need the default resolution of importe map is "estimated". In order to make sure the imported map has the same resolution of the region, we should set the "resolution" to "region"
            safe_import_tif_to_grass(inp, outp, band, overwrite=True, extent='region', resolution="region")
        except RasterEmptyError as re:
            print(f"[DEBUG] Raster {inp} has no valid overlap with region. Filling with NULL. (Detail: {re})")
            gs.run_command("r.mapcalc", expression=f'"{outp}" = null()', overwrite=True)
        except Exception as e:
            print(f"[DEBUG] safe_import_tif_to_grass failed with error: {e}. Falling back to outp=0.")
            gs.run_command("r.mapcalc", expression=f'"{outp}" = 0', overwrite=True)
            
        # FIX in 20260504: Some tile has different lengeds (e.g., TerraClass), therefore, we need to harmonize them.
        if reclassify_params is not None:
            recls_dir = Path(reclassify_params['recls_dir'])
            recls_file = recls_dir / f"{Path(inp).stem}.txt"
            if not recls_file.exists():
                raise FileNotFoundError(f"Reclassification file {recls_file} not found for map {outp}. Please check the reclassification tables.")
            print(f"[DEBUG] Reclassify {outp} using {recls_file}")
            gs.run_command("r.reclass", input=outp, output=outp+"_recl", rules=recls_file, overwrite=True)
            # Now outp+"_recl" is a reclassified map, but in grass, it is not a real map. generate a copy with r.mapcalc
            gs.run_command("r.mapcalc", expression=f'"{outp}" = "{outp}_recl"', overwrite=True)
            gs.run_command("g.remove", flags="f", type="raster", pattern=outp+"_recl")
            # Now outp is a real map.
        # FIX in 20260430: some values are treated as NoData in some maps (e.g., FROM_GLC 2015) but they don't set the meta based on these values. This will cause problem in later processing like mosaic. 
        if setnull is not None:
            print(f"[DEBUG] Set null values in {outp} to {setnull}")
            if isinstance(setnull, dict):
                setnull_val = setnull.get(year) if year in setnull else setnull.get(str(year))
            else:
                setnull_val = setnull
            if setnull_val is not None:
                gs.run_command("r.null", map=outp, setnull=setnull_val)
            else:
                print(f"[DEBUG] No setnull value is provided for {outp} in {year}.")
        else:
            print(f"[DEBUG] No setnull value is provided for {outp}.")
        outs.append(outp)
    return outs
            
@register_preprocessing_step("import_GLC_FCS30D_grass")
def import_GLC_FCS30D_grass(ins, **params):
    year = int(params['year'])
    band = 1
    if 1985 <= year <= 1995:
        band = [1985, 1990, 1995].index(year) + 1 
    elif year == 2024:
        band = 23
    else:
        band = year-2000 + 1
        
    params['band'] = band
    print(f"[DEBUG]Pick band {band} for year {year}")
    return import_grass(ins, **params)