import grass.script as gs

from preprocessors.decorator import register_preprocessing_step

@register_preprocessing_step("reclassify")       
def reclassification(inp, **params):
    """Reclassification to Harmonized legend. The non-reference tiles were reclassified in accordance with the harmonized target legend, following reclassification rules."""
    rule_path = params['rule_path']
    outp = params['rec_outp']
    # set current region to the input raster
    gs.run_command("g.region", raster=inp)
    
    print(f"[{inp}] Before relcassified: ", gs.parse_command("r.stats", input=inp, flags='c'))
    # Note: before `r.reclass`, the `inp` is clipped/mergged to match the tile, which means the `inp` is "tile-specific".  so the `r.reclass` will not be applied in the same raster if in the parallization environment.
    gs.run_command("r.reclass", input=inp, rules= rule_path, output=outp, overwrite=True)
    print(f"[{inp}] After relcassified: ", gs.parse_command("r.stats", input=outp, flags='c'))
    
    return outp