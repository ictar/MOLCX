import os
import unittest

import geopandas as gpd

from clsfied_ref_matcher import tiles_reference_matcher
from utils.path import make_sure_dir_exist
from config import consts


class TilesRefMatcherTest(unittest.TestCase):
    
    def setUp(self):
        # set base dir
        self.ed_basedir = r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\Existing_products"
        self.resdir = os.path.join(os.path.dirname(os.path.realpath(__file__)), r"tmp/result")
        make_sure_dir_exist(self.resdir)
        
    def _get_c1_tiles_area_gdf(self, area):
        tiles_gj = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\Processing_and_data_descriptions\CCI_regions\ESACCI-HRLC-Ph2-Cycle1_tiles.geojson"
        # load
        tiles_gdf = gpd.read_file(tiles_gj)
        tiles_gdf['crs'] = tiles_gdf.crs
        
        tiles_area_gdf = tiles_gdf[tiles_gdf['area']==area][['name', 'geometry', 'crs']]
        print(f"There are {tiles_area_gdf.shape[0]} tiles for area {area}")
        return tiles_area_gdf
        
    def test_tiles_reference_matcher_c1_tiles_africa(self):
        '''For Phase 2 Cycle 1 tiles, Africa'''
        tiles_geojson = r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\CCI_regions\Cycle1_tiles\ESACCI-HRLC-Ph2-Cycle1_tiles_africa.geojson"
        ref_data_dir = os.path.join(self.ed_basedir, r"Africa/2019")
        dst_csv = os.path.join(ref_data_dir, r"gpkg_Cycle1_tiles_africa_2019_prod_exist.csv")
        dst_file = os.path.join(ref_data_dir, r"Cycle1_tiles_africa_2019_prod_exist.gpkg")
        
        geo_column_name='geometry' 
        ref_column_name='Existing_data_location'
        
        tiles_reference_matcher(tiles_geojson, ref_data_dir, dst_csv, dst_file=dst_file, dst_crs=consts.DEFAULT_CRS,geo_column_name=geo_column_name, ref_column_name=ref_column_name)
    
if __name__ == '__main__':
    unittest.main()