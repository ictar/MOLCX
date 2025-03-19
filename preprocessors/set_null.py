import grass.script as gs
        
from preprocessors.decorator import register_preprocessing_step

@register_preprocessing_step("set_null")
def set_null(inp, **params):
    region = params['region']
    setnull = params.get('setnull')
    null_val = params.get('null_val')
    if setnull is None and null_val is None:
        raise Exception("`null` and `setnull` cannot be none at the same time.")
    gs.run_command("g.region", raster=region)
    gs.run_command("r.null", map=inp, setnull=setnull, null=null_val)
    return inp