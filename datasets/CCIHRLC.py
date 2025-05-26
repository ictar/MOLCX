
from collections import namedtuple
from datasets.base import BaseDataset

cci_tif_10m = namedtuple('cci_tif_10m',
                     [
                         'pr1','pr2','proc_lev',
                         'prod_str1','prod_str2','prod_str3',
                         'region','tile_id','resolution',
                         'year_prod','year_satel','version']
                     )

cci_tif_30m = namedtuple('cci_tif_30m',
                     [
                         'pr1','pr2','proc_lev',
                         'prod_str1','prod_str2','prod_str3',
                         'region','tile_id','resolution', 'lctype',
                         'year_prod','year_satel','version']
                     )

ttype_pasers = {
    'cci_tif_10m': cci_tif_10m,
    'cci_tif_30m': cci_tif_30m,
}
def parse_cci_tif_name(name, ttype):
    return ttype_pasers[ttype]._make(name.split('-'))
