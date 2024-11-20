import os, sys, io
import unittest
#import xmlrunner

from molca import MOLCA
from utils.path import make_sure_dir_exist

class MOLCATest(unittest.TestCase):
    def setUp(self):
        # set base dir
        self.basedir = r"S:\InPolimi\ResearchProjects\CCI_HRLC\Phase1\CINECA_processing_and_data"
        self.resdir = os.path.join(os.path.dirname(os.path.realpath(__file__)), r"tmp/result")
        make_sure_dir_exist(self.resdir)
        
    def test_molca_one_tile_africa(self):
        """Test MOLCA based on one tile in Africa
        """  
        pass
        
    def test_molca_one_tile_africa_v2(self):
        """Test MOLCA based on one tile in Africa v2
        """  
        pass
        
        
    def test_molca_one_tile_amazon(self):
        """Test MOLCA based on one tile in Amazon
        """  
        pass
        
    def test_molca_one_tile_amazon_v2(self):
        """Test MOLCA based on one tile in Amazon v2
        """  
        pass
    
    def test_molca_one_tile_molca_only_amazon(self):
        """Test MOLCA based on one tile in only amaozn
        """  
        rr_matcher_fpath =  os.path.join(self.resdir, r"Static_products_processing/MOLCA_only_Amazon/gpkg_amazon_static_prod_exist.csv")
        clsfied_rec_rule = os.path.join(self.basedir,r'Static_products_processing\MOLCA_only_Amazon\ED_reclass_rules\CCI_CP_rec.txt')
        ref_rec_rules = os.path.join(self.basedir,r'Static_products_processing\MOLCA_only_Amazon\ED_reclass_rules')
        clsfied_column_name='CCI_location'
        ref_column_name='Existing_data_location'
        stat_dir=None
        only_tiles = 1     
        
        res = MOLCA(rr_matcher_fpath, clsfied_rec_rule, ref_rec_rules, clsfied_column_name=clsfied_column_name, ref_column_name=ref_column_name, stat_dir=stat_dir, only_tiles=only_tiles)
        print(f"Result: ", res)
        
    def test_molca_one_tile_siberia(self):
        """Test MOLCA based on one tile in Siberia
        """  
        pass
        
    def test_molca_one_tile_siberia_v2(self):
        """Test MOLCA based on one tile in Siberia v2
         
        rr_matcher_fpath = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCOPA\matcher\tmp\result\Static_products_processing\Siberia_v2\gpkg_siberia_static_prod_exist.csv"
        clsfied_rec_rule = os.path.join(self.basedir,r'Static_products_processing\MOLCA_only_Amazon\ED_reclass_rules\CCI_CP_rec.txt')
        ref_rec_rules = os.path.join(self.basedir,r'Static_products_processing\MOLCA_only_Amazon\ED_reclass_rules')
        clsfied_column_name='CCI_location'
        ref_column_name='Existing_data_location'
        stat_dir=None
        only_tiles = 1     
        
        res = MOLCA(rr_matcher_fpath, clsfied_rec_rule, ref_rec_rules, clsfied_column_name=clsfied_column_name, ref_column_name=ref_column_name, stat_dir=stat_dir, only_tiles=only_tiles)
        print(f"Result: ", res)""" 
    
    def test_molca_one_tile_siberia_v22(self):
        """Test MOLCA based on one tile in Siberia v2.2
        """  
        pass
    
    
if __name__ == '__main__':
    unittest.main()
    # Redirect stdout to capture print statements
    #sys.stdout = io.StringIO()
    
    # Run the tests and generate the report
    #with open('test_reports/test_molca.xml', 'wb') as output:
    #    unittest.main(testRunner=xmlrunner.XMLTestRunner(output=output))
    
    # Restore stdout
    #sys.stdout = sys.__stdout__