import pytest
import numpy as np
import pandas as pd
from stats import _compute_pixel_area, compute_class_area, compute_landscape_ecology_metrics
import rasterio
from rasterio.transform import from_origin

def test_compute_pixel_area_geo(tmp_path):
    # Create a mock geotiff 
    # Resolution 10m/0.000089831528 deg at equator
    # Transform: lon_ul=10.0, lat_ul=45.0
    res = 0.000089831528
    transform = from_origin(10.0, 45.0, res, res)
    raster_path = tmp_path / "test_geo.tif"
    
    data = np.zeros((1, 1), dtype='uint8')
    with rasterio.open(
        raster_path, 'w',
        driver='GTiff',
        height=1, width=1,
        count=1, dtype='uint8',
        crs='EPSG:4326',
        transform=transform
    ) as dst:
        dst.write(data, 1)
    
    area = _compute_pixel_area(str(raster_path))
    # At 45 deg, 10m pixel should be around 10*10*cos(lat) if it was simple,
    # but Geod uses spheroid. At equator it's 100m2. At 45 deg, it's roughly 100*cos(45) = 70.7.
    # We just want to check it's positive and roughly correct.
    assert area > 0
    assert 10 <= area <= 110 # wide range as it varies with lat

def test_compute_pixel_area_projected(tmp_path):
    # Resolution 10m/10m
    transform = from_origin(500000, 5000000, 10, 10)
    raster_path = tmp_path / "test_proj.tif"
    
    data = np.zeros((1, 1), dtype='uint8')
    with rasterio.open(
        raster_path, 'w',
        driver='GTiff',
        height=1, width=1,
        count=1, dtype='uint8',
        crs='EPSG:32632', # UTM Zone 32N
        transform=transform
    ) as dst:
        dst.write(data, 1)
    
    area = _compute_pixel_area(str(raster_path))
    # Projected pixel 10x10 = 100.
    assert area == pytest.approx(100.0)

def test_compute_class_area(tmp_path):
    # Create a mock raster with class 1 and 2
    res = 10 # 100m2 per pixel
    transform = from_origin(0, 0, res, res)
    raster_path = tmp_path / "test_class.tif"
    
    # 2x2 raster: [1, 1; 2, 2]
    data = np.array([[1, 1], [2, 2]], dtype='uint8')
    with rasterio.open(
        raster_path, 'w',
        driver='GTiff',
        height=2, width=2,
        count=1, dtype='uint8',
        crs='EPSG:3857', # Projected for simplicity
        transform=transform,
        nodata=255
    ) as dst:
        dst.write(data, 1)
    
    stats = compute_class_area([str(raster_path)])
    
    # Class 1: 2 px -> area=200m2, 0.02 ha
    # Class 2: 2 px -> area=200m2, 0.02 ha
    assert len(stats) == 2
    assert stats[0]['class'] == 1
    assert stats[0]['pixels'] == 2
    assert stats[0]['area_m2'] == 200
    assert stats[0]['area_ha'] == 0.02
    
    assert stats[1]['class'] == 2
    assert stats[1]['pixels'] == 2
    assert stats[1]['area_m2'] == 200
    assert stats[1]['area_ha'] == 0.02

def test_compute_landscape_ecology_metrics(tmp_path):
    # Create a mock raster with some patterns
    # Shape 4x4
    # Nodata is 255
    res = 10 # 100m2 per pixel -> 0.01 ha per pixel
    transform = from_origin(0, 0, res, res)
    raster_path = tmp_path / "test_landscape.tif"
    
    # 4x4 data:
    # 1 1 255 2
    # 1 1 255 2
    # 255 255 3 3
    # 255 255 3 3
    data = np.array([
        [1,   1,   255, 2],
        [1,   1,   255, 2],
        [255, 255, 3,   3],
        [255, 255, 3,   3]
    ], dtype='uint8')
    
    with rasterio.open(
        raster_path, 'w',
        driver='GTiff',
        height=4, width=4,
        count=1, dtype='uint8',
        crs='EPSG:3857', # projected
        transform=transform,
        nodata=255
    ) as dst:
        dst.write(data, 1)
        
    code2label = {1: 'Forest', 2: 'Water', 3: 'Cropland'}
    metrics = compute_landscape_ecology_metrics(str(raster_path), code2label)
    
    assert metrics['total_valid_pixels'] == 10
    assert metrics['total_area_ha'] == pytest.approx(0.10)
    
    # Check Forest (1)
    assert metrics['class_Forest_NP'] == 1
    assert metrics['class_Forest_MPS_ha'] == pytest.approx(0.04)
    assert metrics['class_Forest_PD'] == pytest.approx((1 / 0.10) * 100.0) # 1000
    assert metrics['class_Forest_LPI'] == pytest.approx((0.04 / 0.10) * 100.0) # 40.0
    
    # Check Water (2)
    assert metrics['class_Water_NP'] == 1
    assert metrics['class_Water_MPS_ha'] == pytest.approx(0.02)
    assert metrics['class_Water_LPI'] == pytest.approx((0.02 / 0.10) * 100.0) # 20.0
    
    # Check Cropland (3)
    assert metrics['class_Cropland_NP'] == 1
    assert metrics['class_Cropland_MPS_ha'] == pytest.approx(0.04)
    
    # Check diversity
    # p = [0.4, 0.2, 0.4]
    expected_shdi = - (0.4 * np.log(0.4) + 0.2 * np.log(0.2) + 0.4 * np.log(0.4))
    assert metrics['SHDI'] == pytest.approx(expected_shdi)

