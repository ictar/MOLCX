#!/usr/bin/env python3
"""
export_benchmark_to_gpkg.py
==========================
Export the per-tile comparison results to a GeoPackage (.gpkg) for QGIS. One feature per MGRS tile.

Layers
------
all_results              one row per tile and comparison: overall metrics (OA, Kappa, ...; mIoU skipped), the
                         area-based OA with its standard error, pixel size, valid pixels
results_comparison_wide  one row per tile (and processing / region / year), one column per metric and comparison,
                         e.g. Overall_Accuracy_molca_esa_cci_ph2 next to Overall_Accuracy_molcx_MixOAMajor_3_067_esa_cci_ph2
class_results            one row per tile, comparison and class: UA / PA / F1 with standard errors, mapped and
                         estimated area (ha) with standard errors (Olofsson et al. 2014, CCI = map, reference =
                         MOLCA / MOLCOPA; area_estimation.stratified_estimates, as in build_cci_benchmark_pack.py)

Extra pixels of a MOLCOPA map ("<map> only", e.g. comparison molcx_MixOAMajor_3_067_only_esa_cci_ph2): a MOLCOPA
map is a superset of MOLCA and identical to it where MOLCA has a value, so the confusion matrix of the pixels that
only the MOLCOPA map labels is (MOLCOPA matrix - MOLCA matrix) of the same tile. Its metrics (indices.
metrics_from_confusion_matrix, same values as the comparator's sklearn metrics) and area estimates are added as
one more comparison in every layer, for every tile with both comparisons. Tiles where the difference has negative
counts (the MOLCOPA map is not a superset there) are listed in the skipped CSV.

Tile footprint: the extent of the tile's raster in <Region>_<Year>_UTM/Tiffs/ (the real Sentinel-2 tile, in its
UTM CRS, densified and reprojected to WGS-84); without a raster, the boundary of the 100 km MGRS square
(column Footprint = 'raster' or 'mgrs').

Tiles that are skipped (no .done marker while the folder has markers, unreadable CSV, unknown tile id, no
footprint) are listed with the reason in <output>.skipped.csv. Exit code 1 when nothing could be exported or
the file could not be written; the file is replaced as a whole (no stale layers of an older run).

Usage
-----
python3 export_benchmark_to_gpkg.py --input_dir "path/to/<Region>_<Year>_UTM/Comparison/<set>"
python3 export_benchmark_to_gpkg.py --input_dir <MOLCA>/Siberia_2019_UTM/Comparison/cci_ph2_cycle2 \\
    <MOLCOPA>/Siberia_2019_UTM/Comparison/cci_ph2_cycle2 --output combined.gpkg   # several folders in one file
"""

import argparse
import os
import re
import sys
import warnings
from pathlib import Path

import geopandas as gpd
import mgrs as mgrs_lib
import numpy as np
import pandas as pd
from shapely.geometry import Polygon, box, shape

# validators/area_estimation.py and the pack builder's helpers (same pixel size rule as the pack)
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from area_estimation import stratified_estimates  # noqa: E402
from indices import metrics_from_confusion_matrix  # noqa: E402
from build_cci_benchmark_pack import pixel_size_m, tile_coverage  # noqa: E402
from tile_metric_style import (REFERENCE_COMPARISON, METRIC_LABELS, difference_style,  # noqa: E402
                               extra_comparison_name, is_extra_comparison, metric_style, order_comparisons,
                               short_comp_name, write_layer_styles)

# Suppress mgrs warnings
warnings.filterwarnings("ignore", category=RuntimeWarning, module="mgrs")

UTM_DIR_RE = re.compile(r'^(.*)_(\d{4})_UTM$')
TID_RE = re.compile(r'_([0-9]{2}[A-Z]{3})_')
METRICS_SUFFIX = "_all_metrics_summary.csv"
SKIPPED_METRICS = {"mIoU"}
KEY_COLS = ['Processing', 'Product', 'Region', 'Year', 'Comparison', 'TileID']
WIDE_KEYS = ['Processing', 'Region', 'Year', 'TileID']  # the product is implied by the comparison name


def extract_tid(filename: str):
    """5-char MGRS tile ID between underscores in a comparator.py file name, or None."""
    match = TID_RE.search(filename)
    return match.group(1) if match else None


# ---------------------------------------------------------------------------
# Footprints
# ---------------------------------------------------------------------------

def mgrs_square_polygon(tile_id: str, step: int = 10000):
    """Boundary of the 100 km MGRS square (WGS-84), walked along its four edges so that the grid rotation of UTM
    is kept (not an envelope). The Sentinel-2 tile itself is 109.8 km wide; used only without a raster."""
    m = mgrs_lib.MGRS()
    offsets = list(range(0, 100000, step)) + [99999]
    edge = ([(e, 0) for e in offsets] + [(99999, n) for n in offsets[1:]] +
            [(e, 99999) for e in reversed(offsets[:-1])] + [(0, n) for n in reversed(offsets[:-1])])
    coords = []
    for e, n in edge:
        try:
            lat, lon = m.toLatLon(f"{tile_id}{e:05d}{n:05d}")
            coords.append((lon, lat))
        except Exception:
            pass
    return Polygon(coords) if len(coords) >= 4 else None


def find_tile_raster(utm_dir: Path, tid: str):
    """A raster of the tile in <Region>_<Year>_UTM/Tiffs/ (MOLCA_<TID>_F.tif, MOLCOPA_<TID>_label_*.tif, ...)."""
    tiffs = utm_dir / "Tiffs"
    if not tiffs.is_dir():
        return None
    for f in sorted(tiffs.glob(f"*_{tid}_*.tif")):
        if not f.name.startswith(('.', '_')):
            return f
    return None


def raster_footprint(raster: Path, densify_m: float = 1000.0):
    """(polygon of the raster extent in WGS-84, pixel size in m): the UTM rectangle densified, then reprojected."""
    import rasterio
    from rasterio.warp import transform_geom
    with rasterio.open(raster) as src:
        rect = box(*src.bounds).segmentize(densify_m)
        geom = transform_geom(src.crs, "EPSG:4326", rect.__geo_interface__)
        return shape(geom), float(abs(src.res[0]))


class Footprints:
    """Footprint and pixel size per (UTM folder, tile), computed once."""

    def __init__(self):
        self.cache = {}

    def get(self, utm_dir, tid):
        key = (str(utm_dir), tid)
        if key not in self.cache:
            raster = find_tile_raster(utm_dir, tid) if utm_dir is not None else None
            result = (None, None, None)
            if raster is not None:
                try:
                    poly, res = raster_footprint(raster)
                    result = (poly, res, "raster")
                except Exception as e:
                    print(f"  [WARN] {tid}: could not read the footprint of {raster.name} ({e}); MGRS square used")
            if result[0] is None:
                poly = mgrs_square_polygon(tid)
                result = (poly, None, "mgrs") if poly is not None else (None, None, None)
            self.cache[key] = result
        return self.cache[key]


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def folder_info(input_dir: Path):
    """Processing, Product, Region, Year of <Processing>/<Product>/<Region>_<Year>_UTM/Comparison/<set>, and the
    UTM folder (None values when the folder is not in that layout)."""
    utm = Path(input_dir).resolve().parent.parent
    match = UTM_DIR_RE.match(utm.name)
    if not match:
        return {"Processing": None, "Product": None, "Region": None, "Year": None}, None
    processing = utm.parent.parent.name.replace("_products_processing", "")  # Static / Historic
    return {"Processing": processing, "Product": utm.parent.name, "Region": match.group(1),
            "Year": int(match.group(2))}, utm


def read_square_counts(cm_csv: Path):
    """comparator.py confusion matrix (rows = reference map, columns = CCI) -> counts with rows = CCI (map)."""
    cm = pd.read_csv(cm_csv, index_col=0)
    labels = list(dict.fromkeys(list(cm.index) + list(cm.columns)))
    cm = cm.reindex(index=labels, columns=labels, fill_value=0).fillna(0)
    return cm.T


def matrix_records(counts, px_m, base, geom):
    """Area-based values of one tile's matrix (rows = CCI): overall fields and class rows."""
    px_ha = px_m ** 2 / 1e4
    est = stratified_estimates(counts, counts.sum(axis=1) * px_ha)
    overall = {"Valid_Pixels": int(counts.to_numpy().sum()), "Common_Area_ha": est['overall']['Area'],
               "OA_area": est['overall']['OA'], "OA_area_SE": est['overall']['OA_SE']}
    classes = est['classes'].rename(columns={
        'Area_map': 'Area_map_ha', 'Area_map_SE': 'Area_map_ha_SE',
        'Area_est': 'Area_est_ha', 'Area_est_SE': 'Area_est_ha_SE'})
    map_px, ref_px = counts.sum(axis=1), counts.sum(axis=0)
    class_rows = [{**base, **c, "CCI_Pixels": int(map_px.get(c['Class'], 0)),
                   "Reference_Pixels": int(ref_px.get(c['Class'], 0)), "geometry": geom}
                  for c in classes.to_dict('records')]
    return overall, class_rows


def load_folder(input_dir: Path, footprints: Footprints, skipped: list, matrices=None):
    """Records (overall and per class) of every compare_* folder of one comparison set folder.
    matrices (dict, optional): filled with {(Processing, Region, Year, TileID, Comparison): (counts, overall row)}."""
    info, utm_dir = folder_info(input_dir)
    overall_rows, class_rows = [], []
    comp_dirs = sorted(d for d in input_dir.iterdir() if d.is_dir() and d.name.startswith("compare_"))
    for c_dir in comp_dirs:
        comp_group = c_dir.name.replace("compare_", "", 1)
        base = {**info, "Comparison": comp_group}
        has_markers = any(c_dir.glob("*.done"))
        if not has_markers:
            print(f"  [INFO] {c_dir.name}: no .done markers (results from before the resume mechanism): "
                  f"every tile with metrics is exported")
        metric_files = sorted(f for f in c_dir.glob(f"*{METRICS_SUFFIX}") if not f.name.startswith("."))
        for f in metric_files:
            tid = extract_tid(f.name)
            if tid is None:
                skipped.append({**base, "TileID": None, "File": f.name, "Reason": "no tile id in the file name"})
                continue
            if has_markers and not (c_dir / f"{tid}.done").exists():
                skipped.append({**base, "TileID": tid, "File": f.name, "Reason": "no .done marker (incomplete tile)"})
                continue
            geom, raster_res, source = footprints.get(utm_dir, tid)
            if geom is None:
                skipped.append({**base, "TileID": tid, "File": f.name, "Reason": "no footprint (raster or MGRS)"})
                continue
            try:
                metrics = pd.read_csv(f)
                row = {**base, "TileID": tid}
                for name, value in zip(metrics['Metric'].astype(str), metrics['Value']):
                    if name not in SKIPPED_METRICS:
                        row[name] = float(value)
            except Exception as e:
                skipped.append({**base, "TileID": tid, "File": f.name, "Reason": f"unreadable metrics: {e}"})
                continue

            # area-based estimates from the confusion matrix of the same tile
            stem = f.name[:-len(METRICS_SUFFIX)]
            cm_csv = c_dir / f"{stem}_confusion_matrix.csv"
            px_m, px_fallback = raster_res, False
            if px_m is None:
                tile_pixels, _ = tile_coverage(c_dir / f"count_comparison_{stem}.csv")
                px_m, px_fallback = pixel_size_m(tile_pixels, info["Year"])
            row.update({"Pixel_Size_m": px_m, "Pixel_Size_Guessed": bool(px_fallback), "Footprint": source})
            try:
                counts = read_square_counts(cm_csv)
                overall, rows = matrix_records(counts, px_m, {**base, "TileID": tid}, geom)
                row.update(overall)
                class_rows += rows
                if matrices is not None:
                    matrices[(info["Processing"], info["Region"], info["Year"], tid, comp_group)] = (counts, row)
            except Exception as e:
                print(f"  [WARN] {tid} {comp_group}: no area estimates ({type(e).__name__}: {e})")
            row["geometry"] = geom
            overall_rows.append(row)
    return overall_rows, class_rows


def extra_pixel_records(matrices: dict, skipped: list):
    """Records of the "<map> only" comparisons: (MOLCOPA matrix - MOLCA matrix) per tile, see the module doc."""
    overall_rows, class_rows = [], []
    for (processing, region, year, tid, comp), (counts, row) in matrices.items():
        if comp == REFERENCE_COMPARISON or not comp.startswith("molcx_"):
            continue
        ref = matrices.get((processing, region, year, tid, REFERENCE_COMPARISON))
        if ref is None:
            continue
        name = extra_comparison_name(comp)
        base = {k: row[k] for k in KEY_COLS if k != 'Comparison'} | {"Comparison": name}
        labels = list(dict.fromkeys(list(counts.index) + list(ref[0].index)))
        diff = (counts.reindex(index=labels, columns=labels, fill_value=0)
                - ref[0].reindex(index=labels, columns=labels, fill_value=0))
        if (diff.to_numpy() < 0).any():
            skipped.append({**base, "File": "", "Reason": f"{comp} minus {REFERENCE_COMPARISON} has negative counts "
                                                          f"(not a superset of MOLCA in this tile)"})
            continue
        if diff.to_numpy().sum() == 0:
            skipped.append({**base, "File": "", "Reason": "no extra pixels"})
            continue
        new = {**base, **metrics_from_confusion_matrix(diff.T.to_numpy())}  # rows = reference (y_true)
        for k in ("Pixel_Size_m", "Pixel_Size_Guessed", "Footprint", "geometry"):
            new[k] = row[k]
        overall, rows = matrix_records(diff, row["Pixel_Size_m"], base, row["geometry"])
        new.update(overall)
        overall_rows.append(new)
        class_rows += rows
    return overall_rows, class_rows


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

TEXT_COLS = set(KEY_COLS) | {'Class', 'Footprint', 'geometry'}


def numeric_columns(gdf):
    """Metric columns as numbers (the estimators can return object columns, which GPKG would store as text)."""
    for col in gdf.columns:
        if col not in TEXT_COLS and gdf[col].dtype == object:
            gdf[col] = pd.to_numeric(gdf[col], errors='coerce')
    return gdf


def wide_layer(gdf):
    """One row per tile (processing / region / year / tile), one column per metric and comparison."""
    dup = gdf[gdf.duplicated(subset=KEY_COLS, keep=False)]
    if not dup.empty:
        raise ValueError("the same tile and comparison appears more than once (the same folder given twice?): "
                         + ", ".join(sorted(set(dup['TileID'].astype(str)))))
    metrics = [c for c in gdf.columns if c not in KEY_COLS + ['geometry', 'Footprint', 'Pixel_Size_Guessed']]
    flat = pd.DataFrame(gdf.drop(columns='geometry')).fillna({k: "" for k in WIDE_KEYS})
    wide = flat.pivot_table(index=WIDE_KEYS, columns='Comparison', values=metrics, aggfunc='first')
    wide.columns = [f"{m}_{c}" for m, c in wide.columns]
    wide = wide.reset_index()
    geoms = gdf.assign(**flat[WIDE_KEYS]).drop_duplicates(WIDE_KEYS).set_index(WIDE_KEYS)['geometry']
    wide['geometry'] = [geoms.loc[tuple(k)] for k in wide[WIDE_KEYS].itertuples(index=False)]
    return gpd.GeoDataFrame(wide, geometry='geometry', crs="EPSG:4326")


STYLE_METRICS = ["Overall_Accuracy", "Kappa", "MCC", "OA_area"]


def qgis_styles(layers):
    """Named QGIS styles per layer (stored in the GPKG; QGIS: Layer Properties > Style, or right click > Styles).
    all_results:             <metric> . <map> for OA / Kappa / MCC / OA (area); only that map's rows are drawn
    results_comparison_wide: OA . <map>, and dOA <map> - MOLCA (the reference) for every other map
    class_results:           F1 <class> . <map>, classes by reference area
    Default: OA of the reference map (MOLCA when present), the first difference, F1 of the largest class."""
    styles = []
    gdf = layers["all_results"]
    comps = order_comparisons(gdf['Comparison'].unique())
    ref = comps[0]
    for metric in [m for m in STYLE_METRICS if m in gdf.columns]:
        for comp in comps:
            styles.append({"layer": "all_results", "name": f"{METRIC_LABELS[metric]} · {short_comp_name(comp)}",
                           "qml": metric_style(metric, {"Comparison": comp}),
                           "default": metric == "Overall_Accuracy" and comp == ref,
                           "description": f"{metric} of {comp}, per tile"})

    wide = layers["results_comparison_wide"]
    wide_styles = []
    for comp in [c for c in comps[1:] if not is_extra_comparison(c)]:  # "<map> only": other pixels than MOLCA
        a, b = f"Overall_Accuracy_{comp}", f"Overall_Accuracy_{ref}"
        if a in wide.columns and b in wide.columns:
            wide_styles.append({"layer": "results_comparison_wide",
                                "name": f"ΔOA {short_comp_name(comp)} − {short_comp_name(ref)}",
                                "qml": difference_style(a, b),
                                "description": f"{a} - {b}: > 0 = {short_comp_name(comp)} agrees more with CCI"})
    for comp in comps:
        col = f"Overall_Accuracy_{comp}"
        if col in wide.columns:
            wide_styles.append({"layer": "results_comparison_wide", "name": f"OA · {short_comp_name(comp)}",
                                "qml": metric_style(col), "description": f"{col}, per tile"})
    if wide_styles:
        wide_styles[0]["default"] = True
    styles += wide_styles

    if "class_results" in layers:
        cls = layers["class_results"]
        order = cls.groupby('Class')['Reference_Pixels'].sum().sort_values(ascending=False).index
        first = True
        for comp in comps:
            for c in order:
                styles.append({"layer": "class_results", "name": f"F1 {c} · {short_comp_name(comp)}",
                               "qml": metric_style("F1", {"Comparison": comp, "Class": c}),
                               "default": first, "description": f"F1 of class {c}, {comp}, per tile"})
                first = False
    return styles


def write_gpkg(output_path: Path, layers: dict, styles=None):
    """Writes every layer (and the QGIS styles) into a new file next to the output, then replaces the output
    (no stale layers or styles of an older run)."""
    tmp = output_path.with_name(output_path.stem + ".tmp.gpkg")
    if tmp.exists():
        tmp.unlink()
    try:
        for name, layer in layers.items():
            layer.to_file(tmp, driver="GPKG", layer=name)
        if styles:
            write_layer_styles(tmp, styles)
        os.replace(tmp, output_path)
    finally:
        if tmp.exists():
            tmp.unlink()


def main():
    parser = argparse.ArgumentParser(description="Export the per-tile comparison results to a GeoPackage.")
    parser.add_argument("--input_dir", required=True, nargs="+",
                        help="Comparison set folder(s) (<Region>_<Year>_UTM/Comparison/<set>) with the compare_* folders; "
                             "several folders (e.g. MOLCA and MOLCOPA) go into one file")
    parser.add_argument("--output", default=None,
                        help="Output .gpkg file path (default with one --input_dir: <input_dir>/aggregated_results/benchmark_results.gpkg)")
    args = parser.parse_args()

    input_paths = [Path(d) for d in args.input_dir]
    missing = [str(p) for p in input_paths if not p.is_dir()]
    if missing:
        print(f"[ERROR] Input directory not found: {missing}")
        sys.exit(1)
    if len(input_paths) > 1 and not args.output:
        parser.error("--output is required with several --input_dir")
    output_path = Path(args.output) if args.output else input_paths[0] / "aggregated_results" / "benchmark_results.gpkg"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. Load data
    footprints, skipped, overall_rows, class_rows, matrices = Footprints(), [], [], [], {}
    for p in input_paths:
        print(f"Scanning metrics in: {p}")
        o, c = load_folder(p, footprints, skipped, matrices)
        overall_rows += o
        class_rows += c
    o, c = extra_pixel_records(matrices, skipped)
    if o:
        print(f"Extra pixels of the MOLCOPA maps (MOLCOPA - MOLCA matrices): {len(o)} tile records, "
              f"comparisons {sorted({r['Comparison'] for r in o})}")
    overall_rows += o
    class_rows += c
    skipped_csv = output_path.with_suffix(".skipped.csv")
    pd.DataFrame(skipped, columns=KEY_COLS + ['File', 'Reason']).to_csv(skipped_csv, index=False)
    if skipped:
        print(f"[WARN] {len(skipped)} tile result(s) skipped, see {skipped_csv}:")
        for reason, n in pd.DataFrame(skipped)['Reason'].value_counts().items():
            print(f"         {n} x {reason}")
    if not overall_rows:
        print(f"[ERROR] No metrics exported. Check that *{METRICS_SUFFIX} files exist in compare_* folders.")
        sys.exit(1)

    gdf = numeric_columns(gpd.GeoDataFrame(overall_rows, geometry='geometry', crs="EPSG:4326"))
    n_tiles = gdf.drop_duplicates(['Processing', 'Region', 'Year', 'TileID']).shape[0]
    print(f"Loaded {len(gdf)} records ({n_tiles} tiles) across {gdf['Comparison'].nunique()} comparison groups; "
          f"footprints: {gdf['Footprint'].value_counts().to_dict()}.")
    if (gdf['Footprint'] == 'mgrs').any():
        print("  [INFO] tiles without a raster in <Region>_<Year>_UTM/Tiffs/ use the 100 km MGRS square "
              "(the Sentinel-2 tile is 109.8 km)")
    if gdf['Pixel_Size_Guessed'].any():
        print("  [INFO] pixel size guessed from the year for some tiles (no raster, no count table)")

    # 2. Layers (all built before writing: a failure leaves the previous file untouched)
    try:
        layers = {"all_results": gdf, "results_comparison_wide": wide_layer(gdf)}
        if class_rows:
            layers["class_results"] = numeric_columns(gpd.GeoDataFrame(class_rows, geometry='geometry', crs="EPSG:4326"))
    except Exception as e:
        print(f"[ERROR] Could not build the layers ({type(e).__name__}: {e}); {output_path} not written")
        sys.exit(1)

    # 3. Save (with the QGIS styles)
    print(f"Saving to: {output_path}")
    try:
        styles = qgis_styles(layers)
        write_gpkg(output_path, layers, styles)
    except Exception as e:
        print(f"[ERROR] Could not write {output_path}: {type(e).__name__}: {e}")
        sys.exit(1)
    for name, layer in layers.items():
        named = [s['name'] for s in styles if s['layer'] == name]
        default = next((s['name'] for s in styles if s['layer'] == name and s.get('default')), None)
        print(f"  layer {name}: {len(layer)} features, {len(named)} QGIS styles (default: {default})")

    # Comparisons list for a QGIS Atlas coverage (non-spatial table)
    pd.DataFrame({"Comparison": sorted(gdf['Comparison'].unique())}).to_csv(
        output_path.with_suffix(".comparisons.csv"), index=False)
    print("✅ Export complete!")


if __name__ == "__main__":
    main()
