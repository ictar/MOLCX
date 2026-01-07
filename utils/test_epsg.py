import os, unittest
import rasterio
from pathlib import Path
from epsg import get_epsg_from_tileid

class GetEPSGFromTileIDTest(unittest.TestCase):
    
    def test_several_codes(self):
        # Test cases for various tile IDs
        test_cases = [
            ("50SMG", "32650"),
            ("50SMH", "32650"),
            ("50SMJ", "32650"),
            ("49SMD", "32649"),
            ("49SME", "32649"),
            ("49SMF", "32649"),
        ]
        
        for tile_id, expected_epsg in test_cases:
            result = get_epsg_from_tileid(tile_id)
            self.assertEqual(result, expected_epsg)
            
    def test_realistic_tiles_africa(self):
        tile_dir = Path(r"S:\InPolimi\ResearchProjects\CCI_HRLC\Phase1\CINECA_processing_and_data\CCI_production\v2\Africa_static_2019")
        tiles = list(tile_dir.glob("ESACCI*.tif"))
        print(f"Testing tiles in {tile_dir}:, found {len(list(tiles))} files")
        for tile_name in tiles:
            # example of tile name: ESACCI-HRLC-L4-MERGED-BEST-CLASS-AFRICA-32NPF-00010-p1y-2019-fv01.0.tif
            tile_id = tile_name.stem.split("-")[7]
            #print("Testing tile:", tile_name.name, "with Tile ID:", tile_id)
            epsg_code = get_epsg_from_tileid(tile_id)
            self.assertTrue(epsg_code.startswith("326") or epsg_code.startswith("327"))
            # read the file and check CRS
            with rasterio.open(tile_name) as src:
                crs = src.crs
                self.assertEqual(crs.to_epsg(), int(epsg_code))
    
    def test_realistic_tiles_siberia(self):
        tile_dir = Path(r"S:\InPolimi\ResearchProjects\CCI_HRLC\Phase1\CINECA_processing_and_data\CCI_production\v2\Siberia_static_2019_v2")
        tiles = list(tile_dir.glob("ESACCI*.tif"))
        print(f"Testing tiles in {tile_dir}:, found {len(list(tiles))} files")
        for tile_name in tiles:
            # example of tile name: ESACCI-HRLC-L4-MERGED-BEST-CLASS-AFRICA-32NPF-00010-p1y-2019-fv01.0.tif
            tile_id = tile_name.stem.split("-")[7]
            #print("Testing tile:", tile_name.name, "with Tile ID:", tile_id)
            epsg_code = get_epsg_from_tileid(tile_id)
            self.assertTrue(epsg_code.startswith("326") or epsg_code.startswith("327"))
            # read the file and check CRS
            with rasterio.open(tile_name) as src:
                crs = src.crs
                self.assertEqual(crs.to_epsg(), int(epsg_code))
                
    def test_realistic_tiles_amazonia(self):
        tile_dir = Path(r"S:\InPolimi\ResearchProjects\CCI_HRLC\Phase1\CINECA_processing_and_data\CCI_production\v2\Amazon_static_2019")
        tiles = list(tile_dir.glob("ESACCI*.tif"))
        print(f"Testing tiles in {tile_dir}:, found {len(list(tiles))} files")
        for tile_name in tiles:
            # example of tile name: ESACCI-HRLC-L4-MERGED-BEST-CLASS-AFRICA-32NPF-00010-p1y-2019-fv01.0.tif
            tile_id = tile_name.stem.split("-")[7]
            #print("Testing tile:", tile_name.name, "with Tile ID:", tile_id)
            epsg_code = get_epsg_from_tileid(tile_id)
            self.assertTrue(epsg_code.startswith("326") or epsg_code.startswith("327"))
            # read the file and check CRS
            with rasterio.open(tile_name) as src:
                crs = src.crs
                self.assertEqual(crs.to_epsg(), int(epsg_code))
            
if __name__ == '__main__':
    unittest.main()