#!/usr/bin/env python3
"""
Independent integrity check of the CCI HRLC benchmarking pack (build_cci_benchmark_pack.py)
against the raw per-tile outputs of comparator.py. It deliberately does not import the pack
builder: every number is recomputed from the raw files.

Checks:
  1. per tile: OA / Kappa from comparator.py's *_all_metrics_summary.csv (sklearn, pixel level)
     == OA / Kappa recomputed from the raw *_confusion_matrix.csv == tile_metrics.csv;
     common valid pixels, tile pixels and reference-map (MOLCOPA / MOLCA, --map_name) valid pixels == raw matrix / count_comparison_*.csv;
  2. per region / year / strategy: the raw matrices re-summed here give the same pooled OA, Kappa,
     valid pixels, reference-map coverage, tile count, tile-mean OA and per-class CCI UA / PA / share
     difference as pooled_metrics.csv and pooled_class_metrics.csv;
  3. tile_confusion_long.csv (used by the tile figures) == every non-zero cell of the raw matrices;
  4. optional: every row of summary_region_*.xlsx (super_aggregate_results.py) has the raw OA / Kappa.

Exit code 0 when every check passes, 1 otherwise.
"""
import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

TOL = 1e-6
UTM_DIR_RE = re.compile(r'^(.*)_(\d{4})_UTM$')
STRATEGY_DIR_RE = re.compile(r'^compare_molcx_(.+)_esa_cci_ph2$')
MOLCA_DIR = 'compare_molca_esa_cci_ph2'
TID_RE = re.compile(r'_([0-9]{2}[A-Z]{3})_')


class Report:
    def __init__(self):
        self.failed = []

    def check(self, name, worst, examples=()):
        ok = worst < TOL
        print(f"[{'PASS' if ok else 'FAIL'}] {name} (max abs diff {worst:.3g})")
        if not ok:
            self.failed.append(name)
            for example in list(examples)[:5]:
                print(f"         e.g. {example}")

    def check_equal(self, name, a, b):
        ok = a == b
        print(f"[{'PASS' if ok else 'FAIL'}] {name} ({a} vs {b})")
        if not ok:
            self.failed.append(name)


class Worst:
    """Tracks the largest difference per check, with a few example keys."""
    def __init__(self):
        self.value = defaultdict(float)
        self.examples = defaultdict(list)

    def add(self, name, diff, key):
        if np.isnan(diff):
            diff = np.inf
        self.value[name] = max(self.value[name], diff)
        if diff >= TOL and len(self.examples[name]) < 5:
            self.examples[name].append(f"{key}: {diff:.3g}")


def oa_kappa(matrix):
    m = matrix.astype(float)
    n = m.sum()
    oa = np.trace(m) / n
    pe = (m.sum(axis=0) * m.sum(axis=1)).sum() / n ** 2
    return oa, (oa - pe) / (1 - pe), n


def read_raw_tiles(base_dirs, strategies=None):
    """strategies: keep only these (the --strategies of build_cci_benchmark_pack.py); None = all."""
    tiles = {}
    for base_dir in base_dirs:
        for f in sorted(Path(base_dir).glob("**/Comparison/benchmark_tiles/compare_*/*_confusion_matrix.csv")):
            if f.name.startswith("._"):
                continue
            utm = next((p.name for p in f.parents if UTM_DIR_RE.match(p.name)), None)
            if utm is None:
                continue
            region, year = UTM_DIR_RE.match(utm).groups()
            match = STRATEGY_DIR_RE.match(f.parent.name)
            # MOLCOPA: one folder per strategy; MOLCA: a single comparison folder
            strategy = match.group(1) if match else ("MOLCA" if f.parent.name == MOLCA_DIR else f.parent.name)
            if strategies and strategy not in strategies:
                continue
            tid = TID_RE.search(f.name).group(1)
            key = (strategy, region, year, tid)
            if key in tiles:
                raise ValueError(f"duplicate raw tile {key}: {f}")

            cm = pd.read_csv(f, index_col=0)
            stem = f.name[:-len("_confusion_matrix.csv")]
            metrics = pd.read_csv(f.parent / f"{stem}_all_metrics_summary.csv").set_index("Metric")["Value"]
            counts = pd.read_csv(f.parent / f"count_comparison_{stem}.csv")
            molcopa = pd.to_numeric(counts.iloc[:, 2], errors='coerce').fillna(0)
            nodata = counts["Class Label"].astype(str).str.lower().str.startswith("no data")
            tiles[key] = {"cm": cm, "oa": metrics["Overall_Accuracy"], "kappa": metrics["Kappa"],
                          "tile_px": molcopa.sum(), "valid_px": molcopa[~nodata].sum()}
    return tiles


def check_tiles(tiles, pack_dir, report, ref):
    tm = pd.read_csv(pack_dir / "tile_metrics.csv", dtype={"Year": str}).set_index(["Strategy", "Region", "Year", "TID"])
    report.check_equal("tile count: raw files vs tile_metrics.csv", len(tiles), len(tm))
    report.check_equal("same tile keys in raw files and tile_metrics.csv", set(tiles) == set(tm.index), True)
    w = Worst()
    for key, t in tiles.items():
        oa, kappa, n = oa_kappa(t["cm"].to_numpy())
        w.add("raw sklearn OA == OA from raw matrix", abs(oa - t["oa"]), key)
        w.add("raw sklearn Kappa == Kappa from raw matrix", abs(kappa - t["kappa"]), key)
        w.add("common pixels <= reference-map valid pixels", max(0.0, n - t["valid_px"]), key)
        if key not in tm.index:
            continue
        row = tm.loc[key]
        w.add("tile_metrics OA == raw", abs(row["OA"] - t["oa"]), key)
        w.add("tile_metrics Kappa == raw", abs(row["Kappa"] - t["kappa"]), key)
        w.add("tile_metrics Valid_Pixels == raw matrix total", abs(row["Valid_Pixels"] - n), key)
        w.add("tile_metrics Tile_Pixels == raw count file", abs(row["Tile_Pixels"] - t["tile_px"]), key)
        w.add(f"tile_metrics {ref}_Valid_Pixels == raw count file", abs(row[f"{ref}_Valid_Pixels"] - t["valid_px"]), key)
    for name, value in w.value.items():
        report.check(name, value, w.examples[name])


def check_pooled(tiles, pack_dir, report, ref):
    pooled, members = {}, defaultdict(list)
    for key, t in tiles.items():
        group = key[:3]
        pooled[group] = t["cm"] if group not in pooled else pooled[group].add(t["cm"], fill_value=0)
        members[group].append(key)

    pm = pd.read_csv(pack_dir / "pooled_metrics.csv", dtype={"Year": str})
    pm = pm[pm["Scope"] == "Region-Year"].set_index(["Strategy", "Region", "Year"])
    pc = pd.read_csv(pack_dir / "pooled_class_metrics.csv", dtype={"Year": str})
    pc = pc[pc["Scope"] == "Region-Year"].set_index(["Strategy", "Region", "Year", "Class"])
    report.check_equal("region/year/strategy groups: raw vs pooled_metrics.csv", len(pooled), len(pm))

    w = Worst()
    for group, cm in pooled.items():
        if group not in pm.index:
            w.add("pooled group present in pooled_metrics.csv", np.inf, group)
            continue
        cm = cm.fillna(0)
        labels = sorted(set(cm.index) | set(cm.columns))
        m = cm.reindex(index=labels, columns=labels, fill_value=0).to_numpy(dtype=float)
        oa, kappa, n = oa_kappa(m)
        keys = members[group]
        row = pm.loc[group]
        w.add("pooled OA", abs(row["OA"] - oa), group)
        w.add("pooled Kappa", abs(row["Kappa"] - kappa), group)
        w.add("pooled Valid_Pixels", abs(row["Valid_Pixels"] - n), group)
        w.add("pooled N_Tiles", abs(row["N_Tiles"] - len(keys)), group)
        w.add("pooled OA_TileMean", abs(row["OA_TileMean"] - np.mean([tiles[k]["oa"] for k in keys])), group)
        coverage = sum(tiles[k]["valid_px"] for k in keys) / sum(tiles[k]["tile_px"] for k in keys)
        w.add(f"pooled {ref}_Valid_Ratio", abs(row[f"{ref}_Valid_Ratio"] - coverage), group)

        diag, rows, cols = np.diag(m), m.sum(axis=1), m.sum(axis=0)
        for i, cls in enumerate(labels):
            key = group + (cls,)
            if key not in pc.index:
                if rows[i] + cols[i] > 0:
                    w.add("class present in pooled_class_metrics.csv", np.inf, key)
                continue
            r = pc.loc[key]
            if cols[i] > 0:
                w.add("class CCI_UA", abs(r["CCI_UA"] - diag[i] / cols[i]), key)
            if rows[i] > 0:
                w.add("class CCI_PA", abs(r["CCI_PA"] - diag[i] / rows[i]), key)
            w.add(f"class Share_Diff_CCI_minus_{ref}", abs(r[f"Share_Diff_CCI_minus_{ref}"] - (cols[i] - rows[i]) / n), key)
    for name, value in w.value.items():
        report.check(name + " (raw matrices re-summed)", value, w.examples[name])


def check_tile_confusions(tiles, pack_dir, report, ref):
    tl = pd.read_csv(pack_dir / "tile_confusion_long.csv", dtype={"Year": str})
    tl = tl[tl["Pixels"] != 0]
    pack = tl.groupby(["Strategy", "Region", "Year", "TID", f"{ref}_Class", "CCI_Class"])["Pixels"].sum()
    raw = {}
    for key, t in tiles.items():
        long = t["cm"].stack()
        for (ref, cci), px in long[long != 0].items():
            raw[key + (ref, cci)] = float(px)
    report.check_equal("tile_confusion_long.csv non-zero cells: raw vs pack", len(raw), len(pack))
    w = Worst()
    for key, px in raw.items():
        w.add("tile_confusion_long.csv Pixels == raw matrix cell", abs(pack.get(key, np.nan) - px), key)
    for name, value in w.value.items():
        report.check(name, value, w.examples[name])


def check_region_summaries(tiles, summary_dir, report):
    files = sorted(Path(summary_dir).glob("summary_region_*.xlsx"))
    if not files:
        print(f"[SKIP] no summary_region_*.xlsx in {summary_dir}")
        return
    for f in files:
        region = f.stem[len("summary_region_"):]
        om = pd.read_excel(f, sheet_name="Overall_Metrics", dtype={"Year": str})
        w = Worst()
        for _, r in om.iterrows():
            key = (r["Strategy"], region, r["Year"], r["TID"])
            if key not in tiles:
                w.add(f"{f.name}: row found in raw tiles", np.inf, key)
                continue
            w.add(f"{f.name}: OA == raw", abs(r["Overall_Accuracy"] - tiles[key]["oa"]), key)
            w.add(f"{f.name}: Kappa == raw", abs(r["Kappa"] - tiles[key]["kappa"]), key)
        for name, value in w.value.items():
            report.check(f"{name} ({len(om)} rows)", value, w.examples[name])


def main():
    parser = argparse.ArgumentParser(description="Verify the CCI HRLC benchmarking pack against the raw comparator.py outputs.")
    parser.add_argument("--base_dirs", type=Path, nargs='+', required=True,
                        help="Directories scanned by build_cci_benchmark_pack.py.")
    parser.add_argument("--pack_dir", type=Path, required=True, help="Output directory of build_cci_benchmark_pack.py.")
    parser.add_argument("--map_name", type=str, default="MOLCOPA", choices=["MOLCOPA", "MOLCA"],
                        help="Reference map of the pack (the --map_name of build_cci_benchmark_pack.py).")
    parser.add_argument("--summary_dir", type=Path, default=None,
                        help="Optional summary_by_region/ of super_aggregate_results.py, to check its per-tile rows.")
    parser.add_argument("--strategies", nargs="+", default=None, metavar="STRATEGY",
                        help="Only these strategies (the --strategies of build_cci_benchmark_pack.py). Default: all.")
    args = parser.parse_args()

    report = Report()
    tiles = read_raw_tiles(args.base_dirs, args.strategies)
    print(f"Raw tiles read: {len(tiles)}")
    check_tiles(tiles, args.pack_dir, report, args.map_name)
    check_pooled(tiles, args.pack_dir, report, args.map_name)
    check_tile_confusions(tiles, args.pack_dir, report, args.map_name)
    if args.summary_dir:
        check_region_summaries(tiles, args.summary_dir, report)

    if report.failed:
        print(f"\n[ERROR] {len(report.failed)} check(s) FAILED: {report.failed}")
        sys.exit(1)
    print("\n[SUCCESS] The CCI benchmarking pack matches the raw comparator.py outputs.")


if __name__ == "__main__":
    main()
