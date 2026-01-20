import pytest
import os
import shutil
from pathlib import Path
import geopandas as gpd
from shapely.geometry import Polygon

# 1. Set up GISDBASE automatically if not set
# This is a safety measure to prevent errors on machines without a configured environment.
@pytest.fixture(scope="session", autouse=True)
def setup_grass_env():
    if not os.environ.get('GISDBASE'):
        pytest.skip("GISDBASE environment variable not set. Skipping GRASS tests.")
    yield
