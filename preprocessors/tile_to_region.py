import grass.script as gs
        
from preprocessors.decorator import register_preprocessing_step
from config import consts


@register_preprocessing_step("tile_to_region")
def tile_to_region(ins, **params):
    """Tile clipping/mergging. The extent and resolution of the imported non-reference data tiles were adjusted to the ones of reference tiles. These non-reference tiles were clipped or merged to match the extent of the reference tile."""
    outp = params['outp']

    # Ensure ins is a list of strings
    if isinstance(ins, str):
        ins_list = [ins]
    else:
        ins_list = list(ins)
    
    # set the region for the raster to be merged
    # The user should check the current geographic region settings before running r.patch, to ensure that the region boundaries encompass all of the data desired to be included in the composite map and to ensure that the region resolution is the resolution of the desired data. To set the geographic region settings to one or several raster maps, the g.region program can be used
    gs.run_command("g.region", raster=",".join(ins_list))
    if len(ins_list)>1:
        # merge the raster datasets
        # The GRASS program r.patch allows the user to build a new raster map the size and resolution of the current region by assigning known data values from input raster maps to the cells in this region.
        gs.run_command("r.patch", input=",".join(ins_list), output=outp, overwrite=True, nprocs=consts.NUM_WORKERS)
    else:
        # if after import, only one tile remained, just rename the tile to be cnosistent with merged ones.
        gs.run_command("g.rename", raster=(ins_list[0], outp), overwrite=True)
    
    return outp