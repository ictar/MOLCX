#!/usr/bin/env python3
"""
Independent integrity check of the MOLCA evaluation summary (aggregate_molca_results.py) against
the raw Validation / Stats files. It deliberately does not import the aggregator or its helpers:
every number is recomputed from the raw files, with its own class-name matching.

Checks:
  1. datasets: every raw <Region>_<Year>_UTM folder appears once in compiled_evaluation_overall.csv
     and nothing else does; the same region / year in two input folders is a failure;
  2. per region / year:
     - OA / Kappa recomputed from the raw total_confusion_matrix.csv == total_all_metrics_summary.csv
       == compiled; total samples == matrix total; the tile matrices sum to the total matrix;
     - class PA / UA / F1 / samples recomputed from the total matrix == compiled (undefined = NaN);
     - class area (ha) and ratio == overall_pixel_counts_per_class.csv;
     - overall_valid_ratio == mean tile valid_ratio of tile_stats.gpkg;
     - every class column of the compiled CSV uses a legend label;
  3. per tile (all tiles, not a sample):
     - tile ids == tile_stats.gpkg; every tile with a confusion matrix is compiled;
     - N / OA / Kappa / class PA / UA / F1 / samples recomputed from the tile confusion matrix;
       tiles without a matrix have no OA and 0 samples;
     - SHDI / SIDI / SHEI == landscape_ecology_metrics.csv;
     - valid / nodata ratio and class ratios == tile_stats.gpkg (class missing in the gpkg = 0);
     - class ratios sum to the valid ratio;
  4. valid ratio and class distribution (compiled_evaluation_valid_ratio.csv / _class_distribution.csv):
     - tiles, total / valid / nodata pixels, valid ratio, tile valid ratio quantiles and pixel size
       == tile_stats.gpkg (pixel size from overall_pixel_counts_per_class.csv);
     - class pixels and area == overall_pixel_counts_per_class.csv (a second raw source, besides the
       gpkg tile counts); ratio_of_valid == raw percentage / 100; ratio_of_total == pixels / all pixels;
       NoData == gpkg nodata pixels; the shares of all pixels sum to 1;
  5. optional (--dashboard_html): the embedded data is strict JSON (no NaN) and its overall and tile
     values equal the compiled CSVs (rounded to 4 decimals).

Exit code 0 when every check passes, 1 otherwise.
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

TOL = 1e-6
DASHBOARD_TOL = 5e-5 + 1e-9  # dashboard values are rounded to 4 decimals
UTM_DIR_RE = re.compile(r'^(.*)_(\d{4})_UTM$')
TID_RE = re.compile(r'_([0-9]{2}[A-Z]{3})_')
LEGEND_PATH = Path(__file__).resolve().parents[3] / "config" / "MOLCA_legend.csv"


class Report:
    def __init__(self):
        self.failed = []

    def check(self, name, worst, examples=(), tol=TOL):
        ok = worst < tol
        print(f"[{'PASS' if ok else 'FAIL'}] {name} (max abs diff {worst:.3g})")
        if not ok:
            self.failed.append(name)
            for example in list(examples)[:5]:
                print(f"         e.g. {example}")

    def check_equal(self, name, a, b, examples=()):
        ok = a == b
        print(f"[{'PASS' if ok else 'FAIL'}] {name} ({a} vs {b})")
        if not ok:
            self.failed.append(name)
            for example in list(examples)[:5]:
                print(f"         e.g. {example}")


class Worst:
    """Tracks the largest difference per check, with a few example keys."""
    def __init__(self, tol=TOL):
        self.tol = tol
        self.value = defaultdict(float)
        self.examples = defaultdict(list)

    def add(self, name, a, b, key):
        diff = nan_diff(a, b)
        self.value[name] = max(self.value[name], diff)
        if diff >= self.tol and len(self.examples[name]) < 5:
            self.examples[name].append(f"{key}: {a} vs {b}")

    def report(self, report):
        for name in self.value:
            report.check(name, self.value[name], self.examples[name], tol=self.tol)


def nan_diff(a, b):
    """0 if both are missing, inf if only one is, else the absolute difference."""
    a_missing = a is None or (isinstance(a, float) and np.isnan(a))
    b_missing = b is None or (isinstance(b, float) and np.isnan(b))
    if a_missing and b_missing:
        return 0.0
    if a_missing or b_missing:
        return np.inf
    return abs(float(a) - float(b))


def read_legend():
    legend = pd.read_csv(LEGEND_PATH).dropna(subset=['Class code', 'Label'])
    return {int(r['Class code']): r['Label'] for _, r in legend.iterrows() if str(r['Label']).upper() != 'NO DATA'}


def make_canon(labels):
    """Raw class name -> legend label ('Lichens_and_Mosses' -> 'Lichens and mosses'); None for No data."""
    def key(name):
        return re.sub(r'[\s_\-]+', ' ', str(name)).strip().lower()
    lookup = {key(label): label for label in labels}

    def canon(name):
        if key(name) == 'no data':
            return None
        if key(name) not in lookup:
            raise ValueError(f"raw class name '{name}' not in the legend")
        return lookup[key(name)]
    return canon


def read_cm(path, code2label, canon):
    """Raw confusion matrix as an array in legend order (rows = reference, columns = prediction)."""
    cm = pd.read_csv(path, index_col=0)

    def label(value):
        try:
            return code2label[int(float(value))]
        except (ValueError, TypeError):
            return canon(value)
    cm.index = [label(v) for v in cm.index]
    cm.columns = [label(v) for v in cm.columns]
    labels = list(code2label.values())
    unknown = (set(cm.index) | set(cm.columns)) - set(labels)
    if unknown:
        raise ValueError(f"{path}: classes not in the legend: {unknown}")
    return cm.reindex(index=labels, columns=labels, fill_value=0).to_numpy(dtype=float)


def oa_kappa(m):
    n = m.sum()
    oa = np.trace(m) / n
    pe = (m.sum(axis=0) * m.sum(axis=1)).sum() / n ** 2
    # pe = 1 (one class in both reference and prediction): Kappa is undefined, NaN as in sklearn
    return oa, (oa - pe) / (1 - pe) if pe < 1 else np.nan, n


def class_metrics(m):
    """PA / UA / F1 / support per class. PA and F1 are NaN without reference samples, UA without predictions."""
    diag, ref, pred = np.diag(m), m.sum(axis=1), m.sum(axis=0)
    with np.errstate(divide='ignore', invalid='ignore'):
        pa = np.where(ref > 0, diag / ref, np.nan)
        ua = np.where(pred > 0, diag / pred, np.nan)
        f1 = np.where(diag > 0, 2 * diag / (ref + pred), 0.0)  # = 2 PA UA / (PA + UA)
    f1 = np.where(ref > 0, f1, np.nan)
    return pa, ua, f1, ref


def find_raw_datasets(input_dirs, report):
    datasets, seen = {}, defaultdict(list)
    for base in input_dirs:
        for path in sorted(Path(base).rglob("*_UTM")):
            match = UTM_DIR_RE.match(path.name)
            if match and path.is_dir() and ((path / "Stats").exists() or (path / "Validation").exists()):
                key = (match.group(1), int(match.group(2)))
                seen[key].append(path)
                datasets[key] = path
    dups = {k: v for k, v in seen.items() if len(v) > 1}
    report.check_equal("each region / year found in only one input folder", len(dups), 0,
                       [f"{k}: {[str(p) for p in v]}" for k, v in dups.items()])
    return datasets


def tile_cm_files(raw_path):
    files = {}
    validation = raw_path / "Validation"
    if validation.exists():
        for f in sorted(validation.glob("*_confusion_matrix.csv")):
            if f.name.startswith(("total_", "._")):
                continue
            match = TID_RE.search(f.name)
            if match:
                files[match.group(1)] = f
    return files


def check_datasets(raw, overall, report):
    compiled = list(zip(overall['region'], overall['year'].astype(int)))
    report.check_equal("no duplicate region / year in compiled_evaluation_overall.csv",
                       len(compiled), len(set(compiled)))
    report.check_equal("same region / years in raw folders and compiled_evaluation_overall.csv",
                       set(raw) == set(compiled), True,
                       [f"missing: {sorted(set(raw) - set(compiled))}", f"extra: {sorted(set(compiled) - set(raw))}"])


def check_overall(raw, overall, labels, code2label, canon, report):
    w = Worst()
    rows = overall.assign(year=overall['year'].astype(int)).set_index(['region', 'year'])
    class_cols = [c for c in overall.columns if re.match(r'^(F1|PA|UA|samples|area_ha|ratio)_', c)]
    bad_cols = [c for c in class_cols if c.split('_', 2)[-1] not in labels and c.split('_', 1)[1] not in labels]
    report.check_equal("compiled overall class columns all use legend labels", bad_cols, [])

    for key, path in sorted(raw.items()):
        if key not in rows.index:
            continue
        row = rows.loc[key]
        total_cm = path / "Validation" / "total_confusion_matrix.csv"
        if total_cm.exists():
            m = read_cm(total_cm, code2label, canon)
            oa, kappa, n = oa_kappa(m)
            summary = pd.read_csv(path / "Validation" / "total_all_metrics_summary.csv").set_index("Metric")["Value"]
            w.add("raw summary OA == OA from raw total matrix", summary["Overall_Accuracy"], oa, key)
            w.add("raw summary Kappa == Kappa from raw total matrix", summary["Kappa"], kappa, key)
            w.add("compiled overall_oa == raw", row['overall_oa'], oa, key)
            w.add("compiled overall_kappa == raw", row['overall_kappa'], kappa, key)
            w.add("compiled total_samples == raw matrix total", row['total_samples'], n, key)
            tile_sum = sum((read_cm(f, code2label, canon) for f in tile_cm_files(path).values()), np.zeros_like(m))
            w.add("raw tile matrices sum to the raw total matrix", np.abs(tile_sum - m).max(), 0.0, key)
            pa, ua, f1, support = class_metrics(m)
            for i, cls in enumerate(labels):
                w.add("compiled overall class PA == raw", row.get(f'PA_{cls}', np.nan), pa[i], (*key, cls))
                w.add("compiled overall class UA == raw", row.get(f'UA_{cls}', np.nan), ua[i], (*key, cls))
                w.add("compiled overall class F1 == raw", row.get(f'F1_{cls}', np.nan), f1[i], (*key, cls))
                w.add("compiled overall class samples == raw", row.get(f'samples_{cls}', np.nan), support[i], (*key, cls))
        else:
            w.add("no validation: compiled overall_oa is empty", row['overall_oa'], np.nan, key)
            w.add("no validation: compiled total_samples is 0", row['total_samples'], 0, key)

        areas_csv = path / "Stats" / "overall" / "overall_pixel_counts_per_class.csv"
        if areas_csv.exists():
            for _, a in pd.read_csv(areas_csv).iterrows():
                cls = canon(a['label'])
                if cls is None:
                    continue
                w.add("compiled overall class area_ha == raw", row.get(f'area_ha_{cls}', np.nan), a['area_ha'], (*key, cls))
                w.add("compiled overall class ratio == raw percentage / 100", row.get(f'ratio_{cls}', np.nan),
                      a['percentage'] / 100.0, (*key, cls))

        gpkg = path / "Stats" / "overall" / "tile_stats.gpkg"
        if gpkg.exists():
            stats = gpd.read_file(gpkg, layer="tile_stats", ignore_geometry=True).drop_duplicates('tile_id', keep='last')
            w.add("compiled overall_valid_ratio == mean tile valid_ratio", row['overall_valid_ratio'],
                  stats['valid_ratio'].mean(), key)
    w.report(report)


def check_tiles(raw, tiles, labels, code2label, canon, report):
    w = Worst()
    tiles = tiles.assign(year=tiles['year'].astype(int))
    report.check_equal("no duplicate region / year / tile in compiled_evaluation_tiles.csv",
                       len(tiles), len(tiles.drop_duplicates(['region', 'year', 'tile_id'])))
    compiled = tiles.set_index(['region', 'year', 'tile_id']).to_dict('index')
    missing_cm_tiles, tile_set_diffs = [], []

    for key, path in sorted(raw.items()):
        gpkg = path / "Stats" / "overall" / "tile_stats.gpkg"
        stats = pd.DataFrame()
        if gpkg.exists():
            stats = gpd.read_file(gpkg, layer="tile_stats", ignore_geometry=True)
            stats = stats.drop_duplicates('tile_id', keep='last').set_index('tile_id')
        cm_files = tile_cm_files(path)
        landscape_csv = path / "Stats" / "overall" / "landscape_ecology_metrics.csv"
        landscape = pd.DataFrame()
        if landscape_csv.exists():
            landscape = pd.read_csv(landscape_csv, index_col=0)
            landscape = landscape[~landscape.index.duplicated(keep='last')]

        raw_tids = set(stats.index) if not stats.empty else set(cm_files)
        compiled_tids = {t for (r, y, t) in compiled if (r, y) == key}
        if raw_tids != compiled_tids:
            tile_set_diffs.append(f"{key}: missing {sorted(raw_tids - compiled_tids)[:5]}, extra {sorted(compiled_tids - raw_tids)[:5]}")
        missing_cm_tiles += [f"{key} {t}" for t in cm_files if t not in compiled_tids]

        ratio_cols = {canon(c[len('px_ratio_'):]): c for c in stats.columns if c.startswith('px_ratio_')}
        for tid in sorted(raw_tids & compiled_tids):
            row, tkey = compiled[(*key, tid)], (*key, tid)
            if tid in cm_files:
                m = read_cm(cm_files[tid], code2label, canon)
                oa, kappa, n = oa_kappa(m)
                pa, ua, f1, support = class_metrics(m)
            else:
                oa, kappa, n = np.nan, np.nan, 0
                pa = ua = f1 = np.full(len(labels), np.nan)
                support = np.zeros(len(labels))
            w.add("tile samples_count == raw matrix total", row['samples_count'], n, tkey)
            w.add("tile OA == raw matrix", row['tile_oa'], oa, tkey)
            w.add("tile Kappa == raw matrix", row['tile_kappa'], kappa, tkey)
            for i, cls in enumerate(labels):
                w.add("tile class PA == raw matrix", row[f'PA_{cls}'], pa[i], (*tkey, cls))
                w.add("tile class UA == raw matrix", row[f'UA_{cls}'], ua[i], (*tkey, cls))
                w.add("tile class F1 == raw matrix", row[f'F1_{cls}'], f1[i], (*tkey, cls))
                w.add("tile class samples == raw matrix", row[f'samples_{cls}'], support[i], (*tkey, cls))

            for metric in ('SHDI', 'SIDI', 'SHEI'):
                raw_value = landscape.loc[tid, metric] if tid in landscape.index else np.nan
                w.add(f"tile {metric} == landscape_ecology_metrics.csv", row[metric], raw_value, tkey)

            if tid in stats.index:
                s = stats.loc[tid]
                w.add("tile valid_ratio == tile_stats.gpkg", row['valid_ratio'], s['valid_ratio'], tkey)
                w.add("tile nodata_ratio == tile_stats.gpkg", row['nodata_ratio'], s['nodata_ratio'], tkey)
                for cls in labels:
                    raw_ratio = s[ratio_cols[cls]] if cls in ratio_cols else 0.0
                    w.add("tile class ratio == tile_stats.gpkg (absent class = 0)", row[f'ratio_{cls}'], raw_ratio, (*tkey, cls))
                w.add("tile class ratios sum to valid_ratio",
                      sum(row[f'ratio_{cls}'] for cls in labels), row['valid_ratio'], tkey)

    report.check_equal("compiled tile ids == tile_stats.gpkg tile ids, per region / year", len(tile_set_diffs), 0, tile_set_diffs)
    report.check_equal("every tile with a confusion matrix is compiled", len(missing_cm_tiles), 0, missing_cm_tiles)
    w.report(report)


def check_pixel_summaries(raw, valid_ratio, class_dist, canon, report):
    w = Worst()
    vr = valid_ratio.assign(year=valid_ratio['year'].astype(int)).set_index(['region', 'year'])
    cd = class_dist.assign(year=class_dist['year'].astype(int)).set_index(['region', 'year', 'class'])
    quantiles = {'min': 0.0, 'p10': 0.1, 'p25': 0.25, 'p50': 0.5, 'p75': 0.75, 'p90': 0.9, 'max': 1.0}
    missing = []
    for key, path in sorted(raw.items()):
        gpkg = path / "Stats" / "overall" / "tile_stats.gpkg"
        if not gpkg.exists():
            continue
        if key not in vr.index:
            missing.append(key)
            continue
        stats = gpd.read_file(gpkg, layer="tile_stats", ignore_geometry=True).drop_duplicates('tile_id', keep='last')
        total, valid, nodata = (float(stats[c].sum()) for c in ('total_pixels', 'valid_pixels', 'nodata_pixels'))
        row = vr.loc[key]
        w.add("valid ratio: tiles == gpkg", row['tiles'], len(stats), key)
        w.add("valid ratio: total pixels == gpkg", row['total_pixels'], total, key)
        w.add("valid ratio: valid pixels == gpkg", row['valid_pixels'], valid, key)
        w.add("valid ratio: nodata pixels == gpkg", row['nodata_pixels'], nodata, key)
        w.add("valid ratio == valid / total pixels", row['valid_ratio'], valid / total, key)
        for name, q in quantiles.items():
            w.add("tile valid ratio quantiles == gpkg", row[f'tile_valid_ratio_{name}'], stats['valid_ratio'].quantile(q), (*key, name))
        w.add("tiles below 10% valid == gpkg", row['tiles_valid_ratio_below_10pct'], (stats['valid_ratio'] < 0.1).sum(), key)

        areas_csv = path / "Stats" / "overall" / "overall_pixel_counts_per_class.csv"
        areas = pd.read_csv(areas_csv)
        areas = areas[areas['count'] > 0]
        pixel_area = float((areas['area_m2'] / areas['count']).median())
        w.add("pixel size == overall_pixel_counts area / count", row['pixel_size_m'], round(np.sqrt(pixel_area), 2), key)
        raw_classes = {canon(a['label']): a for _, a in areas.iterrows()}
        shares = 0.0
        for cls in cd.loc[key].index:
            c = cd.loc[(*key, cls)]
            shares += c['ratio_of_total']
            if cls == 'NoData':
                w.add("class distribution: NoData pixels == gpkg", c['pixels'], nodata, key)
                w.add("class distribution: NoData share == gpkg", c['ratio_of_total'], nodata / total, key)
                continue
            a = raw_classes.get(cls)
            raw_pixels = float(a['count']) if a is not None else 0.0
            w.add("class distribution: pixels == overall_pixel_counts", c['pixels'], raw_pixels, (*key, cls))
            w.add("class distribution: area_ha == overall_pixel_counts", c['area_ha'],
                  float(a['area_ha']) if a is not None else 0.0, (*key, cls))
            w.add("class distribution: ratio_of_valid == raw percentage / 100", c['ratio_of_valid'],
                  float(a['percentage']) / 100 if a is not None else 0.0, (*key, cls))
            w.add("class distribution: ratio_of_total == pixels / all pixels", c['ratio_of_total'], raw_pixels / total, (*key, cls))
        w.add("class distribution: shares of all pixels (incl. NoData) sum to 1", shares, 1.0, key)
    report.check_equal("every region / year with tile_stats.gpkg has a valid ratio row", missing, [])
    report.check_equal("same region / years in valid ratio and class distribution CSVs",
                       set(vr.index) == set(cd.index.droplevel('class')), True)
    w.report(report)


def check_dashboard(html_path, overall, tiles, labels, report):
    html = html_path.read_text()
    match = re.search(r'const rawData = (\{.*?\});\n', html, re.S)
    if match is None:
        report.check_equal("dashboard contains rawData", False, True)
        return

    def reject(constant):
        raise ValueError(f"non-JSON constant {constant}")
    try:
        data = json.loads(match.group(1), parse_constant=reject)
    except ValueError as e:
        report.check_equal(f"dashboard rawData is strict JSON ({e})", False, True)
        return
    report.check_equal("dashboard rawData is strict JSON", True, True)

    overall = overall.assign(year=overall['year'].astype(int)).set_index(['region', 'year'])
    tiles = tiles.assign(year=tiles['year'].astype(int)).set_index(['region', 'year', 'tile_id'])
    keys = {(d['region'], int(d['year'])) for d in data.values()}
    report.check_equal("dashboard datasets == compiled overall rows", keys == set(overall.index), True)

    w = Worst(tol=DASHBOARD_TOL)
    tile_count_diffs = []
    for d in data.values():
        key = (d['region'], int(d['year']))
        if key not in overall.index:
            continue
        row = overall.loc[key]
        w.add("dashboard overall OA == compiled", d['overall']['oa'], row['overall_oa'], key)
        w.add("dashboard overall Kappa == compiled", d['overall']['kappa'], row['overall_kappa'], key)
        w.add("dashboard overall N == compiled", d['overall']['N'], row['total_samples'], key)
        for cls, m in d['overall']['class_performance'].items():
            for metric in ('PA', 'UA', 'F1'):
                w.add("dashboard overall class metrics == compiled", m[metric], row.get(f'{metric}_{cls}', np.nan), (*key, cls, metric))

        n_compiled = int((tiles.index.droplevel('tile_id') == key).sum())
        if len(d['tiles']) != n_compiled:
            tile_count_diffs.append(f"{key}: {len(d['tiles'])} vs {n_compiled}")
        for t in d['tiles']:
            tkey = (*key, t['tile_id'])
            if tkey not in tiles.index:
                tile_count_diffs.append(f"{tkey} not compiled")
                continue
            row = tiles.loc[tkey]
            w.add("dashboard tile OA == compiled", t['oa'], row['tile_oa'], tkey)
            w.add("dashboard tile Kappa == compiled", t['kappa'], row['tile_kappa'], tkey)
            w.add("dashboard tile N == compiled", t['N'], row['samples_count'], tkey)
            w.add("dashboard tile SHDI == compiled", t['shdi'], row['SHDI'], tkey)
            w.add("dashboard tile valid_ratio == compiled", t['valid_ratio'], row['valid_ratio'], tkey)
            for cls in labels:
                m = t['metrics'][cls]
                w.add("dashboard tile class metrics == compiled", m['f1'], row[f'F1_{cls}'], (*tkey, cls, 'F1'))
                w.add("dashboard tile class metrics == compiled", m['pa'], row[f'PA_{cls}'], (*tkey, cls, 'PA'))
                w.add("dashboard tile class metrics == compiled", m['ua'], row[f'UA_{cls}'], (*tkey, cls, 'UA'))
                w.add("dashboard tile class ratio == compiled", m['ratio'], row[f'ratio_{cls}'], (*tkey, cls))
    report.check_equal("dashboard tiles == compiled tiles, per region / year", len(tile_count_diffs), 0, tile_count_diffs)
    w.report(report)


def main():
    default_base = Path("/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/evaluation_summary/MOLCA")
    if not default_base.exists():
        default_base = Path("validation_summary")

    parser = argparse.ArgumentParser(description="Verify the MOLCA evaluation summary against the raw files.")
    parser.add_argument("--compiled_tiles", type=Path, default=default_base / "compiled_evaluation_tiles.csv", help="Path to compiled tiles CSV.")
    parser.add_argument("--compiled_overall", type=Path, default=default_base / "compiled_evaluation_overall.csv", help="Path to compiled overall CSV.")
    parser.add_argument("--compiled_valid_ratio", type=Path, default=default_base / "compiled_evaluation_valid_ratio.csv", help="Path to compiled valid ratio CSV.")
    parser.add_argument("--compiled_class_distribution", type=Path, default=default_base / "compiled_evaluation_class_distribution.csv", help="Path to compiled class distribution CSV.")
    parser.add_argument("--dashboard_html", type=Path, default=default_base / "evaluation_dashboard.html", help="Dashboard HTML; skipped if missing.")
    parser.add_argument("--input_dirs", nargs="+", required=True, help="Raw input directories scanned during aggregation.")
    args = parser.parse_args()

    for f in (args.compiled_tiles, args.compiled_overall, args.compiled_valid_ratio, args.compiled_class_distribution):
        if not f.exists():
            print(f"Error: compiled file does not exist: {f}")
            sys.exit(1)
    tiles = pd.read_csv(args.compiled_tiles)
    overall = pd.read_csv(args.compiled_overall)

    code2label = read_legend()
    labels = list(code2label.values())
    canon = make_canon(labels)
    report = Report()

    print("=" * 70)
    print("MOLCA EVALUATION SUMMARY INTEGRITY CHECK")
    print("=" * 70)
    print("\n--- 1. Datasets ---")
    raw = find_raw_datasets(args.input_dirs, report)
    if not raw:
        print("Error: no <Region>_<Year>_UTM folders with Stats or Validation in the input directories.")
        sys.exit(1)
    print(f"Raw datasets: {len(raw)}")
    check_datasets(raw, overall, report)

    print("\n--- 2. Region / year ---")
    check_overall(raw, overall, labels, code2label, canon, report)

    print(f"\n--- 3. Tiles ({len(tiles)}) ---")
    check_tiles(raw, tiles, labels, code2label, canon, report)

    print("\n--- 4. Valid ratio and class distribution ---")
    check_pixel_summaries(raw, pd.read_csv(args.compiled_valid_ratio), pd.read_csv(args.compiled_class_distribution),
                          canon, report)

    print("\n--- 5. Dashboard ---")
    if args.dashboard_html.exists():
        check_dashboard(args.dashboard_html, overall, tiles, labels, report)
    else:
        print(f"[SKIP] {args.dashboard_html} not found")

    print("\n" + "=" * 70)
    if report.failed:
        print(f"[ERROR] {len(report.failed)} check(s) FAILED: {report.failed}")
        sys.exit(1)
    print("[SUCCESS] All checks PASSED.")


if __name__ == "__main__":
    main()
