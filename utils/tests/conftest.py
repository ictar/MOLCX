# tests/conftest.py
import os
import pytest

@pytest.fixture(scope="session")
def grass_available():
    """Skip tests if GRASS is not available"""
    try:
        import grass.script as gs
        gs.gisenv()
        return True
    except Exception:
        pytest.skip("GRASS GIS not available in this environment")
