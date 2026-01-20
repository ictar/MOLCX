import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import grass.script as gs
from utils.raster_grass import safe_import_tif_to_grass
        
from preprocessors.decorator import register_preprocessing_step

@register_preprocessing_step("import_grass")
def import_grass(ins, **params):
    """Import and reprojection. Prior to importing data into the GRASS GIS database, its default CRS was set to WGS84 CRS. Then, the datasets were imported and automatically reprojected if their source CRS was not WGS84."""
    prefix = params['prefix']
    region = params['region']
    band = params.get('band', 1)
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
        #it is necessary to use exception pass here because in some cases raster is empty (only nan values). This happens for GHS raster and GSW because sometimes they show only class of interest with valid number and all the other classes with nan. Therefore we can fix this by creating new raster with 0 (which is value for other classes)
        try:
            # Note that we need the default resolution of importe map is "estimated". In order to make sure the imported map has the same resolution of the region, we should set the "resolution" to "region"
            safe_import_tif_to_grass(inp, outp, band, overwrite=True, extent='region', resolution="region")
        except:
            gs.run_command("r.mapcalc", expression=outp+"=0", overwrite=True)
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