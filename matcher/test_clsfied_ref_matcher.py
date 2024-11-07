import os, sys, io
import unittest
import xmlrunner

from clsfied_ref_matcher import classified_reference_matcher
from utils.path import make_sure_dir_exist
from utils import compare
from config import consts

class ClsfiedRefMatcherTest(unittest.TestCase):
    
    def setUp(self):
        # set base dir
        self.basedir = r"S:\InPolimi\ResearchProjects\CCI_HRLC\Phase1\CINECA_processing_and_data"
        self.resdir = os.path.join(os.path.dirname(os.path.realpath(__file__)), r"tmp/result")
        make_sure_dir_exist(self.resdir)
    
    def _csv_row_handler(self, row):
        p1 = os.path.basename(os.path.normpath(row['CCI_location']))
        p2 = os.path.basename(os.path.normpath(row['Existing_data_location']))
        return f"{p1};{p2};{row['layer']}"
    
    def test_match_cci_and_existing_data_africa(self):
        """Check if it is consistent with `ResearchProjects\\CCI_HRLC\\cPhase1\\CINECA_processing_and_data\\Static_products_processing\\Africa\\Match_CCI_and_existing_data.py`
        NOTPASS maybe because the content in the folders are different with the original one.
        """
        clsfied_data_dir = os.path.join(self.basedir, r"CCI_production/africa_static_2019")
        ref_data_dir = os.path.join(self.basedir, r"Existing_products/Africa_2019")
        dst_crs=consts.DEFAULT_CRS
        dst_csv = os.path.join(self.resdir, r"Static_products_processing/Africa/gpkg_africa_static_prod_exist.csv")
        dst_file = os.path.join(self.resdir, r"Static_products_processing/Africa/africa_static_prod_exist.gpkg")
        
        clsfied_column_name='CCI_location'
        geo_column_name='geometry' 
        ref_column_name='Existing_data_location'
        
        classified_reference_matcher(clsfied_data_dir, ref_data_dir, dst_csv, dst_file=dst_file, dst_crs=dst_crs, clsfied_column_name=clsfied_column_name, geo_column_name=geo_column_name, ref_column_name=ref_column_name)
        
        # check result
        ref_csv = os.path.join(self.basedir, r"Static_products_processing\Africa\gpkg_africa_static_prod_exist.csv")
        ok = compare.csv(ref_csv, dst_csv, self._csv_row_handler)
        self.assertTrue(ok)
     
    def test_match_cci_and_existing_data_africa_v2(self):
        """Check if it is consistent with `ResearchProjects\\CCI_HRLC\\cPhase1\\CINECA_processing_and_data\\Static_products_processing\\Africa_v2\\Match_new_CCI_and_existing_data.py`
        """
        clsfied_data_dir = os.path.join(self.basedir, r"CCI_production/v2/Africa_static_2019")
        ref_data_dir = os.path.join(self.basedir, r"Existing_products/Africa_2019")
        dst_crs=consts.DEFAULT_CRS
        dst_csv = os.path.join(self.resdir, r"Static_products_processing/Africa_v2/gpkg_africa_static_prod_exist.csv")
        dst_file = os.path.join(self.resdir, r"Static_products_processing/Africa_v2/gpd_africa_static_2019_new_tiles.gpkg")
        
        clsfied_column_name='CCI_location'
        geo_column_name='geometry' 
        ref_column_name='Existing_data_location'
        
        classified_reference_matcher(clsfied_data_dir, ref_data_dir, dst_csv, dst_file=dst_file, dst_crs=dst_crs, clsfied_column_name=clsfied_column_name, geo_column_name=geo_column_name, ref_column_name=ref_column_name)
        
        # check result
        ref_csv = os.path.join(self.basedir,r'Static_products_processing\Africa_v2\gpkg_africa_static_prod_exist.csv')
        ok = compare.csv(ref_csv, dst_csv, self._csv_row_handler)
        self.assertTrue(ok)
        
    def test_match_cci_and_existing_data_amazon(self):
        """Check if it is consistent with `ResearchProjects\\CCI_HRLC\\Phase1\\CINECA_processing_and_data\\Static_products_processing\\Amazon\\Match_CCI_and_existing_data.py`
        """
        clsfied_data_dir = os.path.join(self.basedir, r"CCI_production/amazon_static_2019")
        ref_data_dir = os.path.join(self.basedir, r"Existing_products/Amazon_2019")
        dst_crs=consts.DEFAULT_CRS
        dst_csv = os.path.join(self.resdir, r"Static_products_processing/Amazon/gpkg_amazon_static_prod_exist.csv")
        dst_file = os.path.join(self.resdir, r"Static_products_processing/Amazon/gpd_amazon_static_2019_new_tiles.gpkg")
        
        clsfied_column_name='CCI_location'
        geo_column_name='geometry' 
        ref_column_name='Existing_data_location'
        
        classified_reference_matcher(clsfied_data_dir, ref_data_dir, dst_csv, dst_file=dst_file, dst_crs=dst_crs, clsfied_column_name=clsfied_column_name, geo_column_name=geo_column_name, ref_column_name=ref_column_name)
        
        # check result
        ref_csv = os.path.join(self.basedir,r'Static_products_processing\Amazon\gpkg_Amazon_static_prod_exist.csv')
        ok1 = compare.csv(ref_csv, dst_csv, self._csv_row_handler)
        ref_csv = os.path.join(self.basedir,r'Static_products_processing\Amazon\gpkg_amazon_historic_2015_prod_exist.csv')
        ok2 = compare.csv(ref_csv, dst_csv, self._csv_row_handler)
        self.assertTrue(ok1 or ok2)
        
    def test_match_cci_and_existing_data_amazon_V2(self):
        """Check if it is consistent with `ResearchProjects\\CCI_HRLC\\Phase1\\CINECA_processing_and_data\\Static_products_processing\\Amazon_v2\\Match_new_CCI_and_existing_data.py`
        """
        clsfied_data_dir = os.path.join(self.basedir, r"CCI_production/v2/Amazon_static_2019")
        ref_data_dir = os.path.join(self.basedir, r"Existing_products/Amazon_2019")
        dst_crs=consts.DEFAULT_CRS
        dst_csv = os.path.join(self.resdir, r"Static_products_processing/Amazon_v2/gpkg_amazon_static_prod_exist.csv")
        dst_file = os.path.join(self.resdir, r"Static_products_processing/Amazon_v2/gpd_amazon_static_2019_new_tiles.gpkg")
        
        clsfied_column_name='CCI_location'
        geo_column_name='geometry' 
        ref_column_name='Existing_data_location'
        
        classified_reference_matcher(clsfied_data_dir, ref_data_dir, dst_csv, dst_file=dst_file, dst_crs=dst_crs, clsfied_column_name=clsfied_column_name, geo_column_name=geo_column_name, ref_column_name=ref_column_name)
        
        # check result
        ref_csv = os.path.join(self.basedir,r'Static_products_processing\Amazon_v2\gpkg_amazon_static_prod_exist.csv')
        ok = compare.csv(ref_csv, dst_csv, self._csv_row_handler)
       
        self.assertTrue(ok)
        
    def test_match_cci_and_existing_data_molca_only_amazon(self):
        """Check if it is consistent with `ResearchProjects\\CCI_HRLC\Phase1\\CINECA_processing_and_data\\Static_products_processing\\MOLCA_only_Amazon\\Match_new_CCI_and_existing_data.py`
        """
        clsfied_data_dir = os.path.join(self.basedir, r"CCI_production/v2/Amazon_static_2019")
        ref_data_dir = os.path.join(self.basedir, r"Existing_products/Amazon_2019")
        dst_crs=consts.DEFAULT_CRS
        dst_csv = os.path.join(self.resdir, r"Static_products_processing/MOLCA_only_Amazon/gpkg_amazon_static_prod_exist.csv")
        dst_file = os.path.join(self.resdir, r"Static_products_processing/MOLCA_only_Amazon/gpd_amazon_static_2019_new_tiles.gpkg")
        
        clsfied_column_name='CCI_location'
        geo_column_name='geometry' 
        ref_column_name='Existing_data_location'
        
        classified_reference_matcher(clsfied_data_dir, ref_data_dir, dst_csv, dst_file=dst_file, dst_crs=dst_crs, clsfied_column_name=clsfied_column_name, geo_column_name=geo_column_name, ref_column_name=ref_column_name)
        
        # check result
        ref_csv = os.path.join(self.basedir,r'Static_products_processing\MOLCA_only_Amazon/gpkg_amazon_static_prod_exist.csv')
        ok = compare.csv(ref_csv, dst_csv, self._csv_row_handler)
       
        self.assertTrue(ok)
        
    def test_match_cci_and_existing_data_siberia(self):
        """Check if it is consistent with `ResearchProjects\\CCI_HRLC\\Phase1\\CINECA_processing_and_data\\Static_products_processing\\Siberia\\Match_CCI_and_existing_data.py`
        """
        clsfied_data_dir = os.path.join(self.basedir, r"CCI_production/siberia_static_2019")
        ref_data_dir = os.path.join(self.basedir, r"Existing_products/Siberia_2019")
        dst_crs=consts.DEFAULT_CRS
        dst_csv = os.path.join(self.resdir, r"Static_products_processing/Siberia/gpkg_siberia_static_prod_exist.csv")
        dst_file = os.path.join(self.resdir, r"Static_products_processing/Siberia/siberia_static_prod_exist.gpkg")
        
        clsfied_column_name='CCI_location'
        geo_column_name='geometry' 
        ref_column_name='Existing_data_location'
        
        classified_reference_matcher(clsfied_data_dir, ref_data_dir, dst_csv, dst_file=dst_file, dst_crs=dst_crs, clsfied_column_name=clsfied_column_name, geo_column_name=geo_column_name, ref_column_name=ref_column_name)
        
        # check result
        ref_csv = os.path.join(self.basedir,r'Static_products_processing\Siberia\gpkg_siberia_static_prod_exist.csv')
        ok = compare.csv(ref_csv, dst_csv, self._csv_row_handler)
       
        self.assertTrue(ok)
        
    def test_match_cci_and_existing_data_siberia_V2(self):
        """Check if it is consistent with `ResearchProjects\\CCI_HRLC\\Phase1\\CINECA_processing_and_data\\Static_products_processing\\Siberia_v2\\Match_new_CCI_and_existing_data.py`
        """
        # we don't have "CCI_production/v2/Siberia_static_2019", changed based on the referenced csv
        clsfied_data_dir = os.path.join(self.basedir, r"CCI_production/v2/Siberia_static_2019_v2")
        ref_data_dir = os.path.join(self.basedir, r"Existing_products/Siberia_2019")
        dst_crs=consts.DEFAULT_CRS
        dst_csv = os.path.join(self.resdir, r"Static_products_processing/Siberia_v2/gpkg_siberia_static_prod_exist.csv")
        dst_file = os.path.join(self.resdir, r"Static_products_processing/Siberia_v2/gpd_siberia_static_2019_new_tiles.gpkg")
        
        clsfied_column_name='CCI_location'
        geo_column_name='geometry' 
        ref_column_name='Existing_data_location'
        
        classified_reference_matcher(clsfied_data_dir, ref_data_dir, dst_csv, dst_file=dst_file, dst_crs=dst_crs, clsfied_column_name=clsfied_column_name, geo_column_name=geo_column_name, ref_column_name=ref_column_name)
        
        # check result
        ref_csv = os.path.join(self.basedir,r'Static_products_processing/Siberia_v2/gpkg_siberia_static_prod_exist.csv')
        ok = compare.csv(ref_csv, dst_csv, self._csv_row_handler)
       
        self.assertTrue(ok)
        
    def test_match_cci_and_existing_data_siberia_V2_2(self):
        """Check if it is consistent with `ResearchProjects\\CCI_HRLC\\Phase1\\CINECA_processing_and_data\\Static_products_processing\\Siberia_v2.2\\Match_new_CCI_and_existing_data.py`
        """
        clsfied_data_dir = os.path.join(self.basedir, r"CCI_production/v2/Siberia_static_2019_v2")
        ref_data_dir = os.path.join(self.basedir, r"Existing_products/Siberia_2019")
        dst_crs=consts.DEFAULT_CRS
        dst_csv = os.path.join(self.resdir, r"Static_products_processing/Siberia_v2.2/gpkg_siberia_static_prod_exist.csv")
        dst_file = os.path.join(self.resdir, r"Static_products_processing/Siberia_v2.2/gpd_siberia_static_2019_new_tiles.gpkg")
        
        clsfied_column_name='CCI_location'
        geo_column_name='geometry' 
        ref_column_name='Existing_data_location'
        
        classified_reference_matcher(clsfied_data_dir, ref_data_dir, dst_csv, dst_file=dst_file, dst_crs=dst_crs, clsfied_column_name=clsfied_column_name, geo_column_name=geo_column_name, ref_column_name=ref_column_name)
        
        # check result
        ref_csv = os.path.join(self.basedir,r'Static_products_processing/Siberia_v2.2/gpkg_siberia_static_prod_exist.csv')
        ok = compare.csv(ref_csv, dst_csv, self._csv_row_handler)
       
        self.assertTrue(ok)
        
if __name__ == '__main__':
    # Redirect stdout to capture print statements
    sys.stdout = io.StringIO()
    
    # Run the tests and generate the report
    with open('test_reports/test_clsfied_ref_matcher.xml', 'wb') as output:
        unittest.main(testRunner=xmlrunner.XMLTestRunner(output=output))
    
    # Restore stdout
    sys.stdout = sys.__stdout__