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
  cci_benchmark_report_<strategy>.xlsx   report tables for the chosen reference strategy
"""
import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd

from super_aggregate_results import derive_strategy

UTM_DIR_RE = re.compile(r'^(.*)_(\d{4})_UTM$')
TID_RE = re.compile(r'_([0-9]{2}[A-Z]{3})_')
KEYS = ['Scope', 'Strategy', 'Region', 'Year']
SCOPES = {'Region-Year': ['Region', 'Year'], 'Region': ['Region'], 'Year': ['Year'], 'All': []}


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


def load_tile_confusion_long(base_dirs, ref, strategies=None):
    """Returns (tile confusion cells in long form, per-tile coverage and comparison-figure path).
    strategies: keep only these strategies (e.g. MOLCA and one MOLCOPA strategy); None = all."""
    frames, infos = [], []
    for base_dir in base_dirs:
        pattern = "**/Comparison/benchmark_tiles/compare_*/*_confusion_matrix.csv"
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
    ], columns=['Item', 'Description'])


def matrix_sheet_name(region, year):
    parts = [p for p in (region, year) if p != 'All']
    return ("CM_" + "_".join(parts) if parts else "CM_All")[:31]


def write_report(out_path, reference_strategy, pooled_metrics, pooled_class, matrices, ref):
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
    print(f"-> Saved: {out_path}")


def main():
    parser = argparse.ArgumentParser(description="Build a pooled ESA CCI HRLC benchmarking data pack from per-tile confusion matrices.")
    parser.add_argument("--base_dirs", type=Path, nargs='+', required=True,
                        help="Directories to scan for */Comparison/benchmark_tiles/compare_*/*_confusion_matrix.csv.")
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
    tile_long, tile_info = load_tile_confusion_long(args.base_dirs, ref, args.strategies)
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

    write_report(out_dir / f"cci_benchmark_report_{args.reference_strategy}.xlsx",
                 args.reference_strategy, pooled_metrics, pooled_class, matrices, ref)


if __name__ == "__main__":
    main()
