
from collections import namedtuple

cci_tif = namedtuple('cci_tif',
                     [
                         'pr1','pr2','proc_lev',
                         'prod_str1','prod_str2','prod_str3',
                         'region','tile_id','resolution',
                         'year_prod','year_satel','version']
                     )
def parse_tif_name(name):
    return cci_tif._make(name.split('-'))