import os, sys, io
import unittest

from MOLCAP.matcher.legend_matcher_depre import legends_matcher_based_on_cooccurence_matrix, legend_matcher_based_on_semantic_affinity_scores
from utils.path import make_sure_dir_exist
from utils import compare
from config import consts

class LegendMatcherTest(unittest.TestCase):
    def setUp(self):
        self.maps_list = [
            {'name': 'GSW_seasonality', 'tif_dir': r'C:\Users\XU\Documents\XU\CCIHRLC\Phase1\Existing_products\Africa_2000\GSW_seasonality_2000', 'legend_path': r'C:\Users\XU\Documents\XU\CCIHRLC\Phase1\Existing_products\Africa_2000\GSW_legend.csv'},
            {'name': 'GL30', 'tif_dir': r'C:\Users\XU\Documents\XU\CCIHRLC\Phase1\Existing_products\Africa_2000\GL30_2000', 'legend_path': r'C:\Users\XU\Documents\XU\CCIHRLC\Phase1\Existing_products\Africa_2000\GL30_legend.csv', 'nodatas': [0]},
            {'name': 'TreeCover', 'tif_dir': r'C:\Users\XU\Documents\XU\CCIHRLC\Phase1\Existing_products\Africa_2000\TreeCover_2000', 'legend_path': r'C:\Users\XU\Documents\XU\CCIHRLC\Phase1\Existing_products\Africa_2000\TreeCover_legend.csv'},
        ]
        self.res_dir = r'result'
        
    def test_legends_matcher_between_two_mapset(self):
        
        legends_matcher_based_on_cooccurence_matrix(self.maps_list[:2], os.path.join(self.res_dir, 'ccm_2case'))
    
    def test_legends_matcher_between_multiple_mapset(self):
        pass
        #legends_matcher_based_on_cooccurence_matrix(self.maps_list, os.path.join(self.res_dir, 'ccm_ncase'))
        
    def test_legend_matcher_based_on_semantic_affinity_scores(self):
        legend_matcher_based_on_semantic_affinity_scores(self.maps_list, os.path.join(self.res_dir, 'sas_ncase'))
        
    
if __name__ == '__main__':
    unittest.main()