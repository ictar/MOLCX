import pytest
import numpy as np
import pandas as pd
import rasterio
from rasterio.transform import from_origin
from comparator import calc_consistency_matrix

def test_calc_consistency_matrix(tmp_path):
    # Create two mock rasters for consistency comparison
    res = 10 
    transform = from_origin(0, 0, res, res)
    raster_path1 = tmp_path / "thr1.tif"
    raster_path2 = tmp_path / "thr2.tif"
    
    # 2x2 raster:
    # thr1: [1, 2; 1, 1]
    # thr2: [1, 1; 2, 2]
    # pairs: (1,1), (2,1), (1,2), (1,2)
    # labels: [1, 2]
    data1 = np.array([[1, 2], [1, 1]], dtype='uint8')
    data2 = np.array([[1, 1], [2, 2]], dtype='uint8')
    
    with rasterio.open(
        raster_path1, 'w',
        driver='GTiff',
        height=2, width=2,
        count=1, dtype='uint8',
        crs='EPSG:3857',
        transform=transform,
        nodata=255
    ) as dst:
        dst.write(data1, 1)
        
    with rasterio.open(
        raster_path2, 'w',
        driver='GTiff',
        height=2, width=2,
        count=1, dtype='uint8',
        crs='EPSG:3857',
        transform=transform,
        nodata=255
    ) as dst:
        dst.write(data2, 1)
        
    labels = [1, 2]
    # pairs: 
    # row 1 (true class 1): col 1 (pred class 1) -> 1
    # row 1 (true class 1): col 2 (pred class 2) -> 2
    # row 2 (true class 2): col 1 (pred class 1) -> 1
    # Let's see:
    # (1, 1) -> cm[0,0] = 1
    # (2, 1) -> cm[1,0] = 1 (thr1=2, thr2=1)
    # (1, 2) -> cm[0,1] = 2 (thr1=1, thr2=2)
    # (2, 2) -> cm[1,1] = 0
    # Expected CM (row: thr1, col: thr2)
    # [1, 2]
    # [1, 0]
    
    cm = calc_consistency_matrix([str(raster_path1)], [str(raster_path2)], labels, nodata=255)
    
    expected_cm = np.array([[1, 2], [1, 0]])
    np.testing.assert_array_equal(cm, expected_cm)
    
    # test normalized
    cm_norm = calc_consistency_matrix([str(raster_path1)], [str(raster_path2)], labels, nodata=255, normalize=True)
    # row sums: [3, 1]
    # norm cm: [[1/3, 2/3], [1, 0]]
    expected_norm = np.array([[1/3, 2/3], [1, 0]])
    np.testing.assert_array_almost_equal(cm_norm, expected_norm)
