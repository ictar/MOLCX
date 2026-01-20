import os
import pytest
import grass.script as gs
from concurrent.futures import ProcessPoolExecutor, as_completed

from raster_grass import grass_dynamic_location

# Test if session enter and exit work correctly in single process
def test_basic_enter(grass_available):
    with grass_dynamic_location(tile_id=1, epsg_code=32632, cleanup=False):
        env = gs.gisenv()
        assert "LOCATION_NAME" in env
        assert env["MAPSET"] == "PERMANENT"

# Test if CRS is set correctly
def test_crs_correct(grass_available):
    epsg = 32723
    with grass_dynamic_location(tile_id=2, epsg_code=epsg, cleanup=False):
        proj = gs.read_command("g.proj", flags="p")
        assert f"EPSG:{epsg}" in proj
        
# Test if multiple locations are isolated for different tile_ids
def test_location_isolation(grass_available):
    with grass_dynamic_location(tile_id=10, epsg_code=32632, cleanup=False):
        env1 = gs.gisenv()["LOCATION_NAME"]

    with grass_dynamic_location(tile_id=11, epsg_code=32632, cleanup=False):
        env2 = gs.gisenv()["LOCATION_NAME"]

    assert env1 != env2

# For parallel testing
def _worker(tile_id, epsg):
    import os
    import grass.script as gs
    from raster_grass import grass_dynamic_location

    with grass_dynamic_location(tile_id, epsg, cleanup=False):
        env = gs.gisenv()
        return {
            "tile": tile_id,
            "location": env["LOCATION_NAME"],
            "pid": os.getpid(),
        }

# Test if parallel processes get different locations
def test_parallel_locations(grass_available):
    tiles = [
        (1, 32632),
        (2, 32633),
        (3, 32721),
        (4, 32722),
    ]

    with ProcessPoolExecutor(max_workers=4) as exe:
        futures = [exe.submit(_worker, t, e) for t, e in tiles]
        results = [f.result() for f in as_completed(futures)]

    locations = [r["location"] for r in results]
    pids = [r["pid"] for r in results]

    assert len(set(locations)) == len(locations)
    assert len(set(pids)) > 1

# Test if cleanup removes the location directory
def test_cleanup_enabled(grass_available):
    tile_id = 99

    with grass_dynamic_location(tile_id, epsg_code=32632, cleanup=True):
        env = gs.gisenv()
        gisdbase = env["GISDBASE"]
        location = env["LOCATION_NAME"]

    path = os.path.join(gisdbase, location)
    assert not os.path.exists(path)

# Test if exception during session still triggers cleanup
def _worker_fail(tile_id, epsg):
    from raster_grass import grass_dynamic_location
    with grass_dynamic_location(tile_id, epsg, cleanup=True):
        raise RuntimeError("intentional failure")
def test_cleanup_on_exception(grass_available):
    tile_id = 100

    try:
        _worker_fail(tile_id, 32632)
    except RuntimeError:
        pass

    gisdbase = os.environ.get("GISDBASE")
    if gisdbase:
        locs = [d for d in os.listdir(gisdbase) if f"tile_{tile_id}" in d]
        assert len(locs) == 0
