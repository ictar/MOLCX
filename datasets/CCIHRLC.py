
from collections import namedtuple
from datasets.base import BaseDataset

cci_tif = namedtuple('cci_tif',
                     [
                         'pr1','pr2','proc_lev',
                         'prod_str1','prod_str2','prod_str3',
                         'region','tile_id','resolution',
                         'year_prod','year_satel','version']
                     )

class CCIHRLCDataSet(BaseDataset):
    """ESA CCI HRLC"""
    
    def parse_tif_name(self, name):
        return cci_tif._make(name.split('-'))
    
    #TODO
    def load_data(self):
        return super().load_data()
    
    #TODO
    def get_summary(self):
        summary = self.super().get_summary()
        return summary