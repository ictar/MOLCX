import os
from matcher.clsfied_ref_matcher import classified_reference_matcher
from map_generator.molca import MOLCA
from config import consts

def MOLCA_only_Amazon(basedir, resdir):
    # input configs
    clsfied_data_dir = os.path.join(basedir, r"CCI_production/v2/Amazon_static_2019")
    ref_data_dir = os.path.join(basedir, r"Existing_products/Amazon_2019")
    clsfied_rec_rule = os.path.join(basedir,r'Static_products_processing\MOLCA_only_Amazon\ED_reclass_rules\CCI_CP_rec.txt')
    ref_rec_rules = os.path.join(basedir,r'Static_products_processing\MOLCA_only_Amazon\ED_reclass_rules')
    # output configs
    dst_crs=consts.DEFAULT_CRS
    matcher_csv = os.path.join(resdir, r"gpkg_amazon_static_prod_exist.csv")
    matcher_file = os.path.join(resdir, r"gpd_amazon_static_2019_new_tiles.gpkg")
    stat_dir=os.path.join(resdir, "Stats") 
    # other configs
    clsfied_column_name='CCI_location'
    geo_column_name='geometry' 
    ref_column_name='Existing_data_location'
    only_tiles = 1
       
    # tile matching    
    classified_reference_matcher(clsfied_data_dir, ref_data_dir, matcher_csv, dst_file=matcher_file, dst_crs=dst_crs, clsfied_column_name=clsfied_column_name, geo_column_name=geo_column_name, ref_column_name=ref_column_name)
    
    # molca
    res = MOLCA(matcher_csv, clsfied_rec_rule, ref_rec_rules, clsfied_column_name=clsfied_column_name, ref_column_name=ref_column_name, stat_dir=stat_dir, only_tiles=only_tiles)
    print(f"Result: ", res)
    
if __name__ == '__main__':
    basedir = r""
    resdir = os.path.join(basedir, r"Static_products_processing/MOLCA_only_Amazon/Results")
    MOLCA_only_Amazon(basedir, resdir)