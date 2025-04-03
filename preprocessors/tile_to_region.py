import grass.script as gs
        
from preprocessors.decorator import register_preprocessing_step

@register_preprocessing_step("tile_to_region")
def tile_to_region(ins, **params):
    """Tile clipping/mergging. The extent and resolution of the imported non-reference data tiles were adjusted to the ones of reference tiles. These non-reference tiles were clipped or merged to match the extent of the reference tile."""
    region = params['region']
    outp = params['outp']
    
    if len(ins)>1:
        # set the region for the raster to be merged
        gs.run_command("g.region", raster=ins)
        # merge the raster datasets
        gs.run_command("r.patch", input=ins, output=outp, overwrite=True)
    else:
        # if after import, only one tile remained, just rename the tile to be cnosistent with merged ones.
        gs.run_command("g.rename", raster=(ins[0], outp), overwrite=True)
    
    return outp