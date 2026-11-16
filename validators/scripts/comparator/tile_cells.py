#!/usr/bin/env python3
"""
tile_cells.py
=============
Neighbouring MGRS / Sentinel-2 tiles overlap (109.8 km tiles on a 100 km grid: about 10 km on each side, more
across UTM zone boundaries), so tiles drawn with their real footprint cover each other's colour and value.
display_cells() clips every footprint to the Voronoi cell of its centroid (the part closer to its own centre than
to any other tile's centre): a mosaic without overlaps, one cell per tile, used by plot_tile_metric_map.py.
The cells are for display only: every value still describes the whole tile, and the GeoPackage keeps the real
footprints.
"""

import warnings

import geopandas as gpd
import pandas as pd
import shapely


def local_crs(gdf):
    """Lambert azimuthal equal-area centred on the tiles: true shapes and areas at any latitude."""
    c = gdf.to_crs(4326).union_all().centroid
    return f"+proj=laea +lat_0={c.y:.4f} +lon_0={c.x:.4f} +datum=WGS84 +units=m +no_defs"


def display_cells(geoms):
    """Footprints (GeoSeries, one per tile) clipped to the Voronoi cell of their centroid, same index and CRS.
    Use a projected CRS (in degrees the split is approximate but still without overlaps)."""
    if len(geoms) < 2:
        return geoms.copy()
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Geometry is in a geographic CRS")
        centres = geoms.centroid
    envelope = geoms.union_all().envelope
    b = envelope.bounds
    cells = gpd.GeoSeries(shapely.voronoi_polygons(shapely.MultiPoint(list(centres)),
                                                   extend_to=envelope.buffer(max(b[2] - b[0], b[3] - b[1]))).geoms,
                          crs=geoms.crs)
    # voronoi_polygons does not keep the input order: match each centre to the cell that contains it
    owner = gpd.sjoin(gpd.GeoDataFrame(geometry=centres.values, index=geoms.index, crs=geoms.crs),
                      gpd.GeoDataFrame(geometry=cells), predicate="within", how="left")
    owner = owner[~owner.index.duplicated()]['index_right']
    out = []
    for idx, geom in geoms.items():
        j = owner.get(idx)
        clipped = geom.intersection(cells.iloc[int(j)]) if pd.notna(j) else geom
        out.append(clipped if not clipped.is_empty else geom)
    return gpd.GeoSeries(out, index=geoms.index, crs=geoms.crs)

