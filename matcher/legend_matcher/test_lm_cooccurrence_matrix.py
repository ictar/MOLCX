import os, sys, io
import unittest

from lm_cooccurrence_matrix import legends_matcher_based_on_cooccurrence_matrix
from utils.path import make_sure_dir_exist
from utils import compare
from config import consts

class LegendMatcherTest(unittest.TestCase):
    def setUp(self):
        REGION = 'Africa'
        YEAR = 2019
        Map_Data_Base_Dir = os.path.join(r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\Existing_products", REGION, str(YEAR))
        Map_Legend_Base_Dir = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\Processing_and_data_descriptions\CCI_HRLC_data_collection" 
        self.maps_list = [
            {'name': 'GSW',
            'legend_path': os.path.join(Map_Legend_Base_Dir, 'GSW\\GSW_legend.csv'),
            'tif_dir': os.path.join(Map_Data_Base_Dir, 'GSW_Yearly_2019')},
            {'name': 'GWL_FCS30',
            'legend_path': os.path.join(Map_Legend_Base_Dir, 'GWL_FCS30\\GWL_FCS30_legend.csv'),
            'tif_dir': os.path.join(Map_Data_Base_Dir, 'GWL_FCS30D_2019')},
            {'name': 'GLC_FCS30',
            'legend_path': os.path.join(Map_Legend_Base_Dir, 'GLC_FCS30\\GLC_FCS30_legend.csv'),
            'tif_dir': os.path.join(Map_Data_Base_Dir, 'GLC_FCS30D_2019'), 'band': 20},
        ]
        self.res_dir = r'result/test'
        
    def test_legends_matcher_between_two_mapset(self):
        
        legends_matcher_based_on_cooccurrence_matrix(self.maps_list[:2], os.path.join(self.res_dir, 'ccm_2case'))
    
    def test_legends_matcher_between_multiple_mapset(self):
        pass
        #legends_matcher_based_on_cooccurrence_matrix(self.maps_list, os.path.join(self.res_dir, 'ccm_ncase'))
        
    
if __name__ == '__main__':
    unittest.main()