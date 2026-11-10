#!/usr/bin/env python3
"""
Builds a report-ready ESA CCI HRLC benchmarking data pack from the per-tile confusion
matrices written by comparator.py (rows = reference map, columns = CCI HRLC, pixel counts).
The reference map is MOLCOPA (several strategies) or MOLCA (one map), set by --map_name; it names
the <map>_* columns below (MOLCOPA_Class, MOLCA_Class, ...).

All pooled metrics are computed on pixel-summed confusion matrices, so large tiles and
large classes weigh proportionally, and classes absent from a tile never enter as zeros.

Outputs (in --out_dir):
  tile_confusion_long.csv      atomic data: one row per (Strategy, Region, Year, TID, <map> class, CCI class)
  tile_metrics.csv             OA / Kappa / Pontius disagreement per tile, tile coverage and the path of
                               comparator.py's per-tile comparison figure
  pooled_confusion_long.csv    pooled confusion matrices for every scope, in long form
  pooled_metrics.csv           pooled OA / Kappa / disagreement per scope and strategy
  pooled_class_metrics.csv     pooled per-class CCI UA / PA / F1 / IoU and class-area shares
  area_error_matrix_long.csv   error matrix of estimated area proportions p_ij (rows = CCI = map, columns =
                               reference), per tile and per region-year, with standard errors
  area_accuracy_overall.csv    OA from the area proportions with SE / 95% CI, per tile and per region-year
  area_class_metrics.csv       UA / PA / F1, map and reference area shares, mapped area and estimated
                               (sample-based) area per class with SE / 95% CI, per tile and per region-year
  cci_benchmark_report_<strategy>.xlsx   report tables for the chosen reference strategy

Area estimation (Olofsson et al. 2014, validators/area_estimation.py): CCI HRLC is the map (strata = CCI
classes), the reference map gives the reference class. Two standard errors:
  SE_pixel    pixels treated as a stratified random sample (n_ij = pixel counts, W_i = CCI area share);
              per tile and per region-year. The comparison is a census of the tiles and neighbouring pixels
              are correlated, so this SE is formal only and close to 0.
  SE_cluster  benchmark tiles as the sampling units (ratio estimator, linearized variance, no finite-
              population correction); per region-year only, needs at least 2 tiles.
CI95 columns are the half-width of the 95% interval (1.96 SE). Areas use the pixel size of every tile.
"""
import argparse
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from super_aggregate_results import derive_strategy

# validators/area_estimation.py
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from area_estimation import Z95, cluster_estimates, stratified_estimates  # noqa: E402

UTM_DIR_RE = re.compile(r'^(.*)_(\d{4})_UTM$')
TID_RE = re.compile(r'_([0-9]{2}[A-Z]{3})_')
KEYS = ['Scope', 'Strategy', 'Region', 'Year']
SCOPES = {'Region-Year': ['Region', 'Year'], 'Region': ['Region'], 'Year': ['Year'], 'All': []}
S2_TILE_M = 109800  # width of a Sentinel-2 tile (m)
AREA_KEYS = ['Level', 'Strategy', 'Region', 'Year', 'TID']
AREA_CLASS_METRICS = ['UA', 'PA', 'F1', 'p_map', 'p_ref', 'Area_map_ha', 'Area_est_ha']


def find_region_year(path):
    for parent in path.parents:
        match = UTM_DIR_RE.match(parent.name)
        if match:
            return match.group(1), match.group(2)
    return "UNKNOWN", "UNKNOWN"


def load_class_order(legend_csv):
    if legend_csv is None:
        return []
    legend = pd.read_csv(legend_csv).sort_values('Class code')
    return [lbl for lbl in legend['Label'] if not str(lbl).lower().startswith('no data')]


def tile_coverage(count_csv):
    """(all reference-map pixels of the tile, non-NoData ones) from comparator.py's count_comparison_*.csv."""
    if not count_csv.exists():
        return np.nan, np.nan
    counts = pd.read_csv(count_csv)
    ref_counts = pd.to_numeric(counts.iloc[:, 2], errors='coerce').fillna(0)  # 3rd column = reference (map 1) counts
    nodata = counts['Class Label'].astype(str).str.lower().str.startswith('no data')
    return float(ref_counts.sum()), float(ref_counts[~nodata].sum())


def load_tile_confusion_long(base_dirs, ref, strategies=None, comparison_set="benchmark_tiles"):
    """Returns (tile confusion cells in long form, per-tile coverage and comparison-figure path).
    strategies: keep only these strategies (e.g. MOLCA and one MOLCOPA strategy); None = all."""
    frames, infos = [], []
    for base_dir in base_dirs:
        pattern = f"**/Comparison/{comparison_set}/compare_*/*_confusion_matrix.csv"
        for f in sorted(Path(base_dir).glob(pattern)):
            if f.name.startswith("._"):
                continue
            strategy = derive_strategy(f.parent.name)
            if strategies and strategy not in strategies:
                continue
            region, year = find_region_year(f)
            tid_match = TID_RE.search(f.name)
            tid = tid_match.group(1) if tid_match else "UNKNOWN"
            cm = pd.read_csv(f, index_col=0)
            cm.index.name = f'{ref}_Class'
            long = cm.reset_index().melt(id_vars=f'{ref}_Class', var_name='CCI_Class', value_name='Pixels')
            long = long[long['Pixels'] > 0]
            long.insert(0, 'Strategy', strategy)
            long.insert(1, 'Region', region)
            long.insert(2, 'Year', year)
            long.insert(3, 'TID', tid)
            frames.append(long)

            # comparator.py names: <map1>_vs_<map2>_confusion_matrix.csv, count_comparison_<map1>_vs_<map2>.csv,
            # comparison_<TID>_<map1>_<map2>.png
            stem = f.name[:-len("_confusion_matrix.csv")]
            map1, _, map2 = stem.partition("_vs_")
            tile_pixels, valid_pixels = tile_coverage(f.parent / f"count_comparison_{stem}.csv")
            figure = f.parent / f"comparison_{tid}_{map1}_{map2}.png"
            infos.append({'Strategy': strategy, 'Region': region, 'Year': year, 'TID': tid,
                          'Tile_Pixels': tile_pixels, f'{ref}_Valid_Pixels': valid_pixels,
                          'Comparison_Figure': str(figure) if figure.exists() else ""})
        print(f"Scanned {base_dir}")
    if not frames:
        return pd.DataFrame(), pd.DataFrame()
    df = pd.concat(frames, ignore_index=True)
    df['Pixels'] = df['Pixels'].astype('int64')
    return df, pd.DataFrame(infos)


def to_matrix(df_long, class_order, ref):
    cm = df_long.pivot_table(index=f'{ref}_Class', columns='CCI_Class', values='Pixels',
                             aggfunc='sum', fill_value=0)
    present = set(cm.index) | set(cm.columns)
    classes = [c for c in class_order if c in present]
    return cm.reindex(index=classes, columns=classes, fill_value=0)


def safe_div(a, b):
    return np.divide(a, b, out=np.full(np.shape(a), np.nan, dtype=float), where=np.asarray(b) != 0)


def cm_summary(cm):
    m = cm.to_numpy(dtype=float)
    n = m.sum()
    rows, cols = m.sum(axis=1), m.sum(axis=0)
    oa = np.trace(m) / n
    pe = (rows * cols).sum() / n ** 2
    quantity = np.abs(rows - cols).sum() / (2 * n)
    return {
        'Valid_Pixels': int(n),
        'OA': oa,
        'Kappa': (oa - pe) / (1 - pe) if pe < 1 else np.nan,
        'Quantity_Disagreement': quantity,
        'Allocation_Disagreement': (1 - oa) - quantity,
    }


def cm_class_table(cm, ref):
    m = cm.to_numpy(dtype=float)
    n = m.sum()
    diag, rows, cols = np.diag(m), m.sum(axis=1), m.sum(axis=0)
    ua = safe_div(diag, cols)
    pa = safe_div(diag, rows)
    return pd.DataFrame({
        'Class': cm.index,
        'CCI_UA': ua,
        'CCI_PA': pa,
        'F1': safe_div(2 * ua * pa, ua + pa),
        'IoU': safe_div(diag, rows + cols - diag),
        'CCI_Pixels': cols.astype('int64'),
        f'{ref}_Pixels': rows.astype('int64'),
        'CCI_Share': cols / n,
        f'{ref}_Share': rows / n,
        f'Share_Diff_CCI_minus_{ref}': (cols - rows) / n,
    })


def expand_scopes(df):
    """Duplicates rows once per scope, replacing the non-grouped keys by 'All'."""
    frames = []
    for scope, keys in SCOPES.items():
        d = df.copy()
        for k in ('Region', 'Year'):
            if k not in keys:
                d[k] = 'All'
        d.insert(0, 'Scope', scope)
        frames.append(d)
    return pd.concat(frames, ignore_index=True)


def sort_by_scope(df):
    df = df.copy()
    df['Scope'] = pd.Categorical(df['Scope'], categories=list(SCOPES), ordered=True)
    return df.sort_values([c for c in KEYS if c in df.columns], kind='stable').reset_index(drop=True)


def build_tables(tile_long, tile_info, class_order, ref):
    tile_keys = ['Strategy', 'Region', 'Year', 'TID']
    tile_rows = []
    for (strategy, region, year, tid), g in tile_long.groupby(tile_keys):
        tile_rows.append({'Strategy': strategy, 'Region': region, 'Year': year, 'TID': tid,
                          **cm_summary(to_matrix(g, class_order, ref))})
    tile_metrics = pd.DataFrame(tile_rows).merge(tile_info, on=tile_keys, how='left')
    tile_metrics['Common_Valid_Ratio'] = tile_metrics['Valid_Pixels'] / tile_metrics['Tile_Pixels']
    sizes = [pixel_size_m(n, y) for n, y in zip(tile_metrics['Tile_Pixels'], tile_metrics['Year'])]
    tile_metrics['Pixel_Size_m'] = [s for s, _ in sizes]
    tile_metrics['Common_Area_ha'] = tile_metrics['Valid_Pixels'] * tile_metrics['Pixel_Size_m'] ** 2 / 1e4
    fallback = tile_metrics.loc[[f for _, f in sizes], ['Strategy', 'Region', 'Year', 'TID', 'Tile_Pixels']]
    if not fallback.empty:
        print(f"[WARN] pixel size of {len(fallback)} tile(s) not derived from the tile size; set from the year "
              f"(2019: 10 m, else 30 m), e.g.\n{fallback.head().to_string(index=False)}")

    pooled_long = (expand_scopes(tile_long)
                   .groupby(KEYS + [f'{ref}_Class', 'CCI_Class'], observed=True)['Pixels']
                   .sum().reset_index())

    metric_rows, class_frames, matrices = [], [], {}
    for key, g in pooled_long.groupby(KEYS, observed=True):
        cm = to_matrix(g, class_order, ref)
        matrices[key] = cm
        metric_rows.append({**dict(zip(KEYS, key)), **cm_summary(cm)})
        ct = cm_class_table(cm, ref)
        for k, v in zip(KEYS, key):
            ct.insert(KEYS.index(k), k, v)
        class_frames.append(ct)

    tile_stats = (expand_scopes(tile_metrics)
                  .groupby(KEYS, observed=True)
                  .agg(N_Tiles=('TID', 'size'), OA_TileMean=('OA', 'mean'),
                       Tile_Pixels=('Tile_Pixels', 'sum'), **{f'{ref}_Valid_Pixels': (f'{ref}_Valid_Pixels', 'sum')})
                  .reset_index())
    pooled_metrics = pd.DataFrame(metric_rows).merge(tile_stats, on=KEYS, how='left')
    # Reference-map coverage of the benchmark tiles, and the share where both maps have a label
    pooled_metrics[f'{ref}_Valid_Ratio'] = pooled_metrics[f'{ref}_Valid_Pixels'] / pooled_metrics['Tile_Pixels']
    pooled_metrics['Common_Valid_Ratio'] = pooled_metrics['Valid_Pixels'] / pooled_metrics['Tile_Pixels']

    return (tile_metrics, sort_by_scope(pooled_long), sort_by_scope(pooled_metrics),
            sort_by_scope(pd.concat(class_frames, ignore_index=True)), matrices)


# ------------------------------------------------------------------ area estimation ----

def pixel_size_m(tile_pixels, year):
    """(pixel size in m, fallback used): from the pixel count of the whole tile (a 109.8 km Sentinel-2 tile has
    10980^2 pixels at 10 m, 3660^2 at 30 m); else from the year (2019: static 10 m, otherwise historic 30 m)."""
    if pd.notna(tile_pixels) and tile_pixels > 0:
        size = S2_TILE_M / np.sqrt(tile_pixels)
        for candidate in (10, 30):
            if abs(size - candidate) / candidate < 0.05:
                return candidate, False
    return (10 if str(year) == '2019' else 30), True


def _rename_estimates(est, suffix):
    """Estimator output -> (cells, classes, overall) with the SE columns named <metric>_SE_<suffix>."""
    cells = est['cells'].rename(columns={'Map_Class': 'CCI_Class', 'p_ij_SE': f'p_ij_SE_{suffix}'})
    classes = est['classes'].rename(columns={'Area_map': 'Area_map_ha', 'Area_est': 'Area_est_ha',
                                             'Area_map_SE': 'Area_map_ha_SE', 'Area_est_SE': 'Area_est_ha_SE'})
    classes = classes.rename(columns={f'{m}_SE': f'{m}_SE_{suffix}' for m in AREA_CLASS_METRICS})
    overall = {'OA': est['overall']['OA'], f'OA_SE_{suffix}': est['overall']['OA_SE']}
    return cells, classes, overall


def build_area_tables(tile_long, tile_metrics, class_order, ref):
    """Error matrix of estimated area proportions, OA / UA / PA / F1 and area estimates with SEs, per tile
    (pixel SE) and per region-year (pixel SE and tile-cluster SE). CCI = map (rows), reference = columns."""
    px = tile_metrics.set_index(['Strategy', 'Region', 'Year', 'TID'])['Pixel_Size_m']
    cell_frames, class_frames, overall_rows = [], [], []

    def add(keys, cells, classes, overall):
        for frame, out in ((cells, cell_frames), (classes, class_frames)):
            frame = frame.copy()
            for i, (k, v) in enumerate(keys.items()):
                frame.insert(i, k, v)
            out.append(frame)
        overall_rows.append({**keys, **overall})

    tiles_by_group = {}
    for (strategy, region, year, tid), g in tile_long.groupby(['Strategy', 'Region', 'Year', 'TID']):
        counts = to_matrix(g, class_order, ref).T  # rows = CCI (map), columns = reference
        px_ha = px.loc[(strategy, region, year, tid)] ** 2 / 1e4
        est = stratified_estimates(counts, counts.sum(axis=1) * px_ha)
        cells, classes, overall = _rename_estimates(est, 'pixel')
        cells['Area_ha'] = cells['Pixels'] * px_ha
        overall.update({'N_Tiles': 1, 'Pixel_Size_m': px.loc[(strategy, region, year, tid)],
                        'Valid_Pixels': counts.to_numpy().sum(), 'Area_ha': est['overall']['Area']})
        add({'Level': 'Tile', 'Strategy': strategy, 'Region': region, 'Year': year, 'TID': tid}, cells, classes, overall)
        tiles_by_group.setdefault((strategy, region, year), []).append((counts, px_ha))

    for (strategy, region, year), tiles in tiles_by_group.items():
        pooled = sum(c.reindex(index=class_order, columns=class_order, fill_value=0) for c, _ in tiles)
        keep = (pooled.sum(axis=0) + pooled.sum(axis=1)) > 0
        pooled = pooled.loc[keep, keep]
        map_area = sum(c.sum(axis=1).reindex(pooled.index, fill_value=0) * a for c, a in tiles)
        p_cells, p_classes, p_overall = _rename_estimates(stratified_estimates(pooled, map_area), 'pixel')
        cluster = cluster_estimates([c.reindex(index=pooled.index, columns=pooled.columns, fill_value=0) * a
                                     for c, a in tiles])
        c_cells, c_classes, c_overall = _rename_estimates(cluster, 'cluster')
        # point estimates from the area-weighted pooled matrix (cluster form); pixel SEs from the stratified form
        cells = c_cells.drop(columns='Area').merge(
            p_cells[['CCI_Class', 'Reference_Class', 'Pixels', 'p_ij_SE_pixel']], on=['CCI_Class', 'Reference_Class'], how='left')
        cells['Area_ha'] = c_cells['Area'].to_numpy()
        classes = c_classes.merge(p_classes[['Class'] + [f'{m}_SE_pixel' for m in AREA_CLASS_METRICS]], on='Class', how='left')
        sizes = sorted({round(np.sqrt(a * 1e4)) for _, a in tiles})
        overall = {'OA': c_overall['OA'], 'OA_SE_pixel': p_overall['OA_SE_pixel'], 'OA_SE_cluster': c_overall['OA_SE_cluster'],
                   'N_Tiles': len(tiles), 'Pixel_Size_m': sizes[0] if len(sizes) == 1 else "/".join(map(str, sizes)),
                   'Valid_Pixels': pooled.to_numpy().sum(), 'Area_ha': cluster['overall']['Area']}
        add({'Level': 'Region-Year', 'Strategy': strategy, 'Region': region, 'Year': year, 'TID': 'All'}, cells, classes, overall)

    cells = pd.concat(cell_frames, ignore_index=True)
    classes = pd.concat(class_frames, ignore_index=True)
    overall = pd.DataFrame(overall_rows)
    for df, metrics in ((cells, ['p_ij']), (classes, AREA_CLASS_METRICS), (overall, ['OA'])):
        for m in metrics:
            for kind in ('pixel', 'cluster'):
                if f'{m}_SE_{kind}' not in df:
                    df[f'{m}_SE_{kind}'] = np.nan
                df[f'{m}_CI95_{kind}'] = Z95 * df[f'{m}_SE_{kind}']

    cell_cols = AREA_KEYS + ['CCI_Class', 'Reference_Class', 'Pixels', 'Area_ha', 'p_ij',
                             'p_ij_SE_pixel', 'p_ij_CI95_pixel', 'p_ij_SE_cluster', 'p_ij_CI95_cluster']
    metric_cols = lambda m: [m, f'{m}_SE_pixel', f'{m}_CI95_pixel', f'{m}_SE_cluster', f'{m}_CI95_cluster']
    class_cols = AREA_KEYS + ['Class'] + [c for m in AREA_CLASS_METRICS for c in metric_cols(m)]
    overall_cols = AREA_KEYS + ['N_Tiles', 'Pixel_Size_m', 'Valid_Pixels', 'Area_ha'] + metric_cols('OA')
    order = {'Region-Year': 0, 'Tile': 1}
    sort = lambda df: df.sort_values(['Strategy', 'Region', 'Year', 'Level', 'TID'],
                                     key=lambda c: c.map(order) if c.name == 'Level' else c, kind='stable')
    return sort(cells[cell_cols]), sort(classes[class_cols]), sort(overall[overall_cols])


def area_matrix_sheet(cells, classes, overall):
    """Report layout of one region-year: p_ij (rows CCI, columns reference) with totals, UA by row, PA / F1 by column."""
    p = cells.pivot(index='CCI_Class', columns='Reference_Class', values='p_ij')
    order = list(classes['Class'])
    p = p.reindex(index=order, columns=order)
    c = classes.set_index('Class').reindex(order)
    table = p.copy()
    table['Total (p_i.)'] = c['p_map']
    for col in ('UA', 'UA_SE_pixel', 'UA_SE_cluster'):
        table[col] = c[col]
    extra = {'Total (p_.j)': c['p_ref']}
    for m in ('PA', 'F1'):
        for col in (m, f'{m}_SE_pixel', f'{m}_SE_cluster'):
            extra[col] = c[col]
    table = pd.concat([table, pd.DataFrame(extra).T])
    for name in ('OA', 'OA_SE_pixel', 'OA_SE_cluster'):
        table.loc[name, 'Total (p_i.)'] = overall[name]
    table.index.name = 'CCI HRLC (rows) \\ reference (cols): area proportion'
    return table


def write_sheet(writer, df, name):
    df.to_excel(writer, sheet_name=name, index=False)
    ws = writer.sheets[name]
    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = ws.dimensions


def readme_table(reference_strategy, ref, n_strategies):
    reference = (f"{ref} strategy '{reference_strategy}' is treated as the reference" if n_strategies > 1
                 else f"{ref} is treated as the reference")
    coverage = ("Only pixels labelled by the reference strategy are assessed; stricter strategies cover less of each tile "
                "(see Strategy_Sensitivity and summary_global_performance.xlsx)." if n_strategies > 1
                else f"Only pixels labelled by {ref} (not NoData) are assessed; see {ref}_Valid_Ratio in Overview.")
    return pd.DataFrame([
        ('Reference', f"{reference}; ESA CCI HRLC is the map being assessed."),
        ('Confusion matrices', f'Rows = {ref} class, columns = CCI HRLC class, values = pixel counts on pixels valid in both maps ({ref} grid).'),
        ('Pooling', 'Scope metrics are computed on the pixel-summed confusion matrix of all tiles in the scope, not averaged over tiles.'),
        ('Scope', "Region-Year / Region / Year / All; 'All' in Region or Year means pooled over that dimension."),
        ('OA_TileMean', 'Unweighted mean of per-tile OA, shown only for comparison with the pooled OA.'),
        ('N_Tiles', 'Number of tile x year combinations pooled.'),
        ('CCI_UA', f"User's accuracy of CCI HRLC: share of pixels CCI labels as the class that {ref} also labels as that class."),
        ('CCI_PA', f"Producer's accuracy of CCI HRLC: share of {ref} pixels of the class that CCI labels correctly."),
        (f'CCI_Share / {ref}_Share', 'Class share of the common valid area in each map; Share_Diff > 0 means CCI maps more of the class.'),
        ('Quantity / Allocation Disagreement', 'Pontius decomposition of 1 - OA.'),
        ('Coverage caveat', coverage),
        ('EM_<Region>_<Year>', f"Error matrix of estimated area proportions (Olofsson et al. 2014): rows = CCI HRLC (map, strata), "
                               f"columns = {ref} (reference), p_ij = share of the common valid area; UA per row, PA / F1 per "
                               "column, OA below; all with standard errors."),
        ('Area_<Region>_<Year>', f"Mapped area of every CCI class and sample-based area estimate (area of the {ref} class), in ha, "
                                 "with SE and 95% CI half-width (CI95 = 1.96 SE)."),
        ('Tile_OA_Area / Tile_Class_Area', 'The same estimates per tile (pixel SE only).'),
        ('SE_pixel', 'Pixels treated as a stratified random sample (n_ij = pixel counts, W_i = CCI class area share). '
                     'The comparison is a census of the benchmark tiles and neighbouring pixels are correlated, so this SE '
                     'is formal only and close to 0.'),
        ('SE_cluster', 'Benchmark tiles as the sampling units (ratio estimator, linearized variance, no finite-population '
                       'correction); region-year only, needs at least 2 tiles. The tiles are not a probability sample, '
                       'so this SE describes the variation between tiles, not a design-based uncertainty for the region.'),
        ('Agreement, not accuracy', f"All values measure agreement of CCI HRLC with {ref} on the common valid area of the "
                                    "benchmark tiles, not accuracy against reference data or areas of the whole region."),
    ], columns=['Item', 'Description'])


def matrix_sheet_name(region, year):
    parts = [p for p in (region, year) if p != 'All']
    return ("CM_" + "_".join(parts) if parts else "CM_All")[:31]


def write_report(out_path, reference_strategy, pooled_metrics, pooled_class, matrices, ref, area_tables=None):
    ref_metrics = pooled_metrics[pooled_metrics['Strategy'] == reference_strategy].drop(columns='Strategy')
    ref_class = pooled_class[pooled_class['Strategy'] == reference_strategy].drop(columns='Strategy')

    by_region = pooled_metrics[pooled_metrics['Scope'].isin(['Region', 'All'])]
    sensitivity = by_region.pivot_table(index='Strategy', columns='Region',
                                        values=['OA', 'Kappa', 'Valid_Pixels'], observed=True)
    overall_oa = by_region[by_region['Scope'] == 'All'].set_index('Strategy')['OA']
    sensitivity = sensitivity.loc[overall_oa.sort_values(ascending=False).index]

    with pd.ExcelWriter(out_path, engine='openpyxl') as writer:
        write_sheet(writer, readme_table(reference_strategy, ref, pooled_metrics['Strategy'].nunique()), 'README')
        write_sheet(writer, ref_metrics.round(4), 'Overview')
        write_sheet(writer, ref_class.round(4), 'Class_Accuracy')
        sensitivity.round(4).to_excel(writer, sheet_name='Strategy_Sensitivity')

        for (scope, strategy, region, year), cm in matrices.items():
            if strategy != reference_strategy:
                continue
            table = cm.copy()
            table[f'Total_{ref}'] = table.sum(axis=1)
            table.loc['Total_CCI'] = table.sum(axis=0)
            table.index.name = f'{ref} (rows) \\ CCI HRLC (cols)'
            table.to_excel(writer, sheet_name=matrix_sheet_name(region, year))

        if area_tables is not None:
            cells, classes, overall = (t[t['Strategy'] == reference_strategy].drop(columns='Strategy') for t in area_tables)
            ry = lambda df: df[df['Level'] == 'Region-Year']
            for (region, year), o in ry(overall).groupby(['Region', 'Year']):
                sel = lambda df: df[(df['Level'] == 'Region-Year') & (df['Region'] == region) & (df['Year'] == year)]
                area_matrix_sheet(sel(cells), sel(classes), o.iloc[0]).to_excel(
                    writer, sheet_name=f"EM_{region}_{year}"[:31])
                area_cols = ['Class'] + [c for c in classes.columns if c.startswith(('Area_map_ha', 'Area_est_ha', 'p_map', 'p_ref'))]
                write_sheet(writer, sel(classes)[area_cols], f"Area_{region}_{year}"[:31])
            tiles = lambda df: df[df['Level'] == 'Tile'].drop(columns='Level')
            write_sheet(writer, tiles(overall), 'Tile_OA_Area')
            write_sheet(writer, tiles(classes), 'Tile_Class_Area')
    print(f"-> Saved: {out_path}")


def main():
    parser = argparse.ArgumentParser(description="Build a pooled ESA CCI HRLC benchmarking data pack from per-tile confusion matrices.")
    parser.add_argument("--base_dirs", type=Path, nargs='+', required=True,
                        help="Directories to scan for */Comparison/<comparison_set>/compare_*/*_confusion_matrix.csv.")
    parser.add_argument("--comparison_set", type=str, default="benchmark_tiles",
                        help="Sub-folder of <Region>_<Year>_UTM/Comparison/ to read (benchmark_tiles, cci_ph2_cycle2, ...). "
                             "Default: benchmark_tiles.")
    parser.add_argument("--out_dir", type=Path, default=None,
                        help="Output directory. Defaults to <first base_dir>/super_aggregated_results/cci_benchmark_pack.")
    parser.add_argument("--legend", type=Path, default=None,
                        help="MOLCA legend CSV (columns 'Class code', 'Label') used to order classes.")
    parser.add_argument("--map_name", type=str, default="MOLCOPA", choices=["MOLCOPA", "MOLCA"],
                        help="Reference map compared with CCI HRLC; names the <map>_* columns. Default: MOLCOPA.")
    parser.add_argument("--reference_strategy", type=str, default=None,
                        help="Strategy used as reference in the Excel report (CSV outputs include all strategies). "
                             "Default: the only strategy if there is one (MOLCA), else Majority_3_09.")
    parser.add_argument("--strategies", nargs="+", default=None, metavar="STRATEGY",
                        help="Only these strategies, e.g. 'MOLCA MixOAMajor_3_067' to put MOLCA and the MOLCOPA mix "
                             "map in one pack (pass the MOLCA and MOLCOPA dirs in --base_dirs). Default: all.")
    args = parser.parse_args()

    out_dir = args.out_dir or (args.base_dirs[0] / "super_aggregated_results" / "cci_benchmark_pack")
    out_dir.mkdir(parents=True, exist_ok=True)

    ref = args.map_name
    tile_long, tile_info = load_tile_confusion_long(args.base_dirs, ref, args.strategies, args.comparison_set)
    if tile_long.empty:
        print("No confusion matrix files found.")
        return

    class_order = load_class_order(args.legend)
    class_order += [c for c in pd.unique(tile_long[[f'{ref}_Class', 'CCI_Class']].values.ravel())
                    if c not in class_order]

    strategies = sorted(tile_long['Strategy'].unique())
    if args.reference_strategy is None:
        args.reference_strategy = strategies[0] if len(strategies) == 1 else "Majority_3_09"
    if args.reference_strategy not in strategies:
        print(f"Reference strategy '{args.reference_strategy}' not found. Available: {strategies}")
        return
    print(f"Loaded {len(tile_long)} confusion cells, {tile_long.groupby(['Strategy', 'Region', 'Year', 'TID']).ngroups} tile matrices.")

    tile_metrics, pooled_long, pooled_metrics, pooled_class, matrices = build_tables(tile_long, tile_info, class_order, ref)

    tile_long.to_csv(out_dir / "tile_confusion_long.csv", index=False)
    tile_metrics.to_csv(out_dir / "tile_metrics.csv", index=False)
    pooled_long.to_csv(out_dir / "pooled_confusion_long.csv", index=False)
    pooled_metrics.to_csv(out_dir / "pooled_metrics.csv", index=False)
    pooled_class.to_csv(out_dir / "pooled_class_metrics.csv", index=False)
    print(f"-> Saved CSV tables to {out_dir}")

    area_tables = build_area_tables(tile_long, tile_metrics, class_order, ref)
    for name, table in zip(("area_error_matrix_long.csv", "area_class_metrics.csv", "area_accuracy_overall.csv"), area_tables):
        table.to_csv(out_dir / name, index=False)
    print(f"-> Saved area-estimation tables (error matrix of area proportions, metrics with SE) to {out_dir}")

    write_report(out_dir / f"cci_benchmark_report_{args.reference_strategy}.xlsx",
                 args.reference_strategy, pooled_metrics, pooled_class, matrices, ref,
                 area_tables=(area_tables[0], area_tables[1], area_tables[2]))


if __name__ == "__main__":
    main()
