import grass.script as gs

from preprocessors.decorator import register_preprocessing_step

@register_preprocessing_step("threshold")        
def threshold(inp, **params):
    """map values in specific range to specific value. Written for GHS-BUILT-S R2023A and Tree canopy cover"""
    # set the region for the raster to be calculated
    gs.run_command("g.region", raster=inp)
    
    print("[DEBUG] Before threshold: ", gs.parse_command("r.stats", input=inp, flags='c'))
    min_val = params['min_val']
    max_val = params['max_val']
    inside_val = params['inside_val']
    outside_val="null()" if params.get('outside_val') is None else params['outside_val']
    outp = f"{inp}_threshold"
    expression = f"{outp} = if({inp} >= {min_val} && {inp} <= {max_val}, {inside_val}, {outside_val})"
    
    # calulcate
    # By default r.mapcalc uses the current region as computational region that was set with g.region for processing
    gs.run_command("r.mapcalc", expression=expression, overwrite=True)


    return outp