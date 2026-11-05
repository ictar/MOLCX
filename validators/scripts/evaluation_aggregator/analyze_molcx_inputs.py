#!/usr/bin/env python
"""
Input analysis of MOLCOPA / MOLCA: consistency checks, labels and NoData, votes.

Two stages:
  tiles      one npz of statistics per tile in <out_dir>/tiles/<product>/<Region>_<Year>/<tid>.npz
             (parallel, skipped when the npz exists, so an interrupted run can be resumed);
  aggregate  sums the tile statistics to product x region x year and product x all regions x year
             (regions are pooled within a year, years are never pooled), writes the CSVs and the figures.
`all` (default) runs both.

Inputs (--input_dirs): folders holding <Region>_<Year>_UTM/Tiffs, e.g.
  .../Static_products_processing/MOLCOPA   MOLCOPA_<tid>.tif (10 bands v_ik, 255 = no vote),
                                           MOLCOPA_<tid>_mcm_count.tif (m_i), MOLCOPA_<tid>_label_<strategy>.tif
  .../Historic_products_processing/MOLCA   MOLCA_<tid>_F.tif (label only)
The product (MOLCOPA / MOLCA) and the processing (Static / Historic) are read from the path.

Notation (as in molcx/molcopa.py):
  m_i      number of multi-class maps with a value at pixel i
  v_ik     share of those maps voting class k, after the binary maps removed classes (so S_i = sum_k v_ik <= 1)
  c_ik     = m_i v_ik, votes left for class k
  anchors  pixels where label_N has a value (N: all m_i >= 2 maps agree, the MOLCA rule)
NoData types (mutually exclusive, anchors + types = all pixels):
  no_map          m = 0
  all_removed     m > 0 and S = 0 (all votes removed by the binary maps, or a binary conflict)
  single_map      m = 1 and S > 0 (N needs at least 2 maps)
  one_class_left  m >= 2, votes for one class only, but some votes removed (S < 1)
  disagree        votes for two or more classes
MOLCA tiles have no votes: their NoData is one type, `nodata`.

Outputs in <out_dir>: tile_summary.csv, rule_checks.csv, nodata_composition.csv, class_counts.csv,
votes_hist.csv, margin_hist.csv, margin_by_votes.csv, vote_patterns.csv, patch_size_hist.csv,
distance_hist.csv, distance_summary.csv; figures (PNG + SVG) in figures/, the plotted values in figures/data/.

Usage:
  python analyze_molcx_inputs.py --input_dirs .../Static_products_processing/MOLCOPA \
      .../Historic_products_processing/MOLCOPA .../Static_products_processing/MOLCA \
      .../Historic_products_processing/MOLCA --out_dir .../evaluation_summary/molcx_input_analysis --workers 16
  python analyze_molcx_inputs.py --self_test
"""
import argparse
import ast
import json
import os
import re
import sys
import tempfile
import traceback
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import Window
from scipy import ndimage
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.ticker import PercentFormatter

# Ensure workspace root is in sys.path
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
sys.path.append(REPO_ROOT)
from config import consts
from plot_molcopa_valid_ratio import (
    CATEGORICAL, GRID, INK, INK_2, MUTED, RC, SEQUENTIAL_BLUE, SURFACE,
    ordered_thresholds, region_name, save, style_axes,
)
from plot_molca_valid_ratio import add_note, save_data

NODATA = consts.DEFAULT_TARGET_NO_DATA  # 255


def display_name(name):
    """'Lichens_and_Mosses' -> 'Lichens and mosses', the class names of the figures."""
    name = name.replace('_', ' ')
    return name[0] + name[1:].lower()


# MOLCOPA band order = MOLCA_Label_Codes without 'No data' (molcopa_generator writes the class bands in this order)
BAND_CLASSES = [c for c in consts.MOLCA_Label_Codes if c != 'No data']
CODES = np.array([consts.MOLCA_Label_Codes[c] for c in BAND_CLASSES])
CLASS_NAMES = [display_name(c) for c in BAND_CLASSES]
CODE_TO_IDX = np.full(256, -1, dtype=np.int16)
CODE_TO_IDX[CODES] = np.arange(len(CODES))
LEGEND_COLORS = consts.MOLCA_Labels_Colors  # map colours, as in the comparator.py maps

KINDS = ['anchor', 'no_map', 'all_removed', 'single_map', 'one_class_left', 'disagree', 'nodata']
NODATA_KINDS = KINDS[1:]
KIND_LABELS = {
    'anchor': 'anchor (labelled)', 'no_map': 'no map (m = 0)', 'all_removed': 'all votes removed (S = 0)',
    'single_map': 'single map (m = 1)', 'one_class_left': 'one class left (S < 1)',
    'disagree': 'disagreement', 'nodata': 'NoData',
}
KIND_COLORS = {
    'anchor': CATEGORICAL[0], 'no_map': MUTED, 'all_removed': CATEGORICAL[7], 'single_map': CATEGORICAL[3],
    'one_class_left': CATEGORICAL[2], 'disagree': CATEGORICAL[1], 'nodata': CATEGORICAL[1],
}

BLOCK_ROWS = 512
MAX_M = 63                      # m and the vote margin are clipped to this in the 2D histogram and the patterns
VOTE_BITS = 5                   # votes per class in the pattern code (<= 31)
TOP_PATTERNS_PER_TILE = 500
PATCH_BINS = 40                 # patch size bins: [2^b, 2^(b+1)) pixels
DIST_EDGES = np.r_[0.0, np.geomspace(5, 2e5, 91), np.inf]  # metres
THUMB_SIZE = 500                # thumbnails are about this many pixels wide
ALL_REGIONS = 'all_regions'
MOLCOPA_FILE = re.compile(r'^MOLCOPA_([A-Za-z0-9]+)\.tif$')
MOLCA_FILE = re.compile(r'^MOLCA_([A-Za-z0-9]+)_F\.tif$')
DATASET_DIR = re.compile(r'^(.+)_(\d{4})_UTM$')


# ------------------------------------------------------------------ discovery ----

def processing_name(dataset_dir):
    """.../Static_products_processing/MOLCOPA/Africa_2019_UTM -> 'Static'."""
    name = Path(dataset_dir).parent.parent.name
    return name[:-len('_products_processing')] if name.endswith('_products_processing') else name


def find_datasets(input_dirs):
    """{(product, region, year): dataset dir}; a region / year found twice for a product stops the script."""
    datasets = {}
    for input_dir in input_dirs:
        input_dir = Path(input_dir)
        product = 'MOLCOPA' if 'MOLCOPA' in input_dir.parts else 'MOLCA' if 'MOLCA' in input_dir.parts else None
        if product is None:
            raise ValueError(f"Cannot tell MOLCOPA from MOLCA for {input_dir}: no such folder in the path")
        for d in sorted(input_dir.iterdir()):
            match = DATASET_DIR.match(d.name)
            if not match or not (d / 'Tiffs').is_dir():
                continue
            key = (product, match.group(1), int(match.group(2)))
            if key in datasets:
                raise ValueError(f"{key} found twice: {datasets[key]} and {d}")
            datasets[key] = d
    return datasets


def tile_ids(dataset_dir, product):
    pattern = MOLCOPA_FILE if product == 'MOLCOPA' else MOLCA_FILE
    return sorted(m.group(1) for f in os.listdir(dataset_dir / 'Tiffs') if (m := pattern.match(f)))


def tile_jobs(args):
    datasets = find_datasets(args.input_dirs)
    if args.regions:
        datasets = {k: v for k, v in datasets.items() if k[1] in args.regions}
    if args.years:
        datasets = {k: v for k, v in datasets.items() if k[2] in args.years}
    jobs = []
    for (product, region, year), d in sorted(datasets.items()):
        tids = tile_ids(d, product)
        if args.tiles:
            tids = [t for t in tids if t in args.tiles]
        if args.max_tiles_per_dataset:
            tids = tids[:args.max_tiles_per_dataset]
        # static MOLCA of the same region / year, to cross-check label N
        molca_dir = datasets.get(('MOLCA', region, year)) if product == 'MOLCOPA' else None
        print(f"{product} {region} {year} ({processing_name(d)}): {len(tids)} tiles in {d}")
        for tid in tids:
            out = Path(args.out_dir) / 'tiles' / product / f"{region}_{year}" / f"{tid}.npz"
            if out.exists() and not args.overwrite:
                continue
            jobs.append(dict(product=product, processing=processing_name(d), region=region, year=year, tid=tid,
                             tiffs=str(d / 'Tiffs'), molca_tiffs=str(molca_dir / 'Tiffs') if molca_dir else None,
                             out=str(out), block_rows=BLOCK_ROWS, thumb_size=THUMB_SIZE))
    return jobs


# ------------------------------------------------------------------ strategies ----

def strategy_rule(name):
    """
    Label rule of a strategy as in get_label_class (molcx/molcopa.py), on integer votes: (has_label(m, cmax), M, T).
    The thresholds are parsed from the name: Majority_3_067 -> M = 3, T = 0.67.
    """
    if name == 'N':
        return lambda m, cmax: (m >= 2) & (cmax == m)
    if name == 'N-1':
        return lambda m, cmax: (m >= 3) & (cmax >= m - 1)
    match = re.match(r'^(Majority|MixOAMajor)_(\d+)_(\d+)$', name)
    if not match:
        return None
    M = int(match.group(2))
    t = match.group(3)
    T = float(t[0] + '.' + t[1:]) if len(t) > 1 else float(t)

    def majority(m, cmax):
        with np.errstate(divide='ignore', invalid='ignore'):
            return (m >= M) & (cmax / np.maximum(m, 1) > T)
    if match.group(1) == 'Majority':
        return majority
    return lambda m, cmax: majority(m, cmax) | ((m == 2) & (cmax == 2))


def label_files(tiffs, tid):
    prefix = f"MOLCOPA_{tid}_label_"
    out = {}
    for f in os.listdir(tiffs):
        if f.startswith(prefix) and f.endswith('.tif'):
            out[f[len(prefix):-4]] = os.path.join(tiffs, f)
    return out


# ------------------------------------------------------------------ tile stage ----

def mode_downsample(arr, f, values):
    h, w = (arr.shape[0] // f) * f, (arr.shape[1] // f) * f
    blocks = arr[:h, :w].reshape(h // f, f, w // f, f)
    counts = np.stack([(blocks == v).sum(axis=(1, 3)) for v in values])
    return np.asarray(values, dtype=arr.dtype)[counts.argmax(0)]


def mean_downsample(arr, f):
    h, w = (arr.shape[0] // f) * f, (arr.shape[1] // f) * f
    return arr[:h, :w].reshape(h // f, f, w // f, f).mean(axis=(1, 3)).astype(np.float32)


def spatial_stats(anchor, kind, pixel_size):
    """Patch sizes of the NoData (4-connected) and distance of every NoData pixel to the nearest anchor."""
    nd = ~anchor
    labels, n_patches = ndimage.label(nd)
    sizes = np.bincount(labels.ravel())[1:]
    del labels
    b = np.minimum(np.floor(np.log2(np.maximum(sizes, 1))).astype(int), PATCH_BINS - 1)
    patch_pixels = np.bincount(b, weights=sizes, minlength=PATCH_BINS).astype(np.int64)
    patch_count = np.bincount(b, minlength=PATCH_BINS).astype(np.int64)

    dist_hist = np.zeros((len(KINDS), len(DIST_EDGES) - 1), dtype=np.int64)
    if anchor.any() and nd.any():
        dist = ndimage.distance_transform_edt(nd).astype(np.float32) * pixel_size
        for k in range(1, len(KINDS)):
            sel = kind == k
            if sel.any():
                dist_hist[k] = np.histogram(dist[sel], bins=DIST_EDGES)[0]
    else:  # no anchor in the tile: every NoData pixel is infinitely far
        dist = np.full(anchor.shape, np.nan, dtype=np.float32)
        for k in range(1, len(KINDS)):
            dist_hist[k, -1] = int((kind == k).sum())
    dist[anchor] = 0
    return dict(n_patches=n_patches, patch_pixels=patch_pixels, patch_count=patch_count,
                max_patch=int(sizes.max()) if len(sizes) else 0), dist_hist, dist


def analyze_molcopa_tile(job):
    tiffs, tid = job['tiffs'], job['tid']
    labels = label_files(tiffs, tid)
    strategies = ordered_thresholds(labels)
    rules = {s: strategy_rule(s) for s in strategies}
    srcs = {'v': rasterio.open(os.path.join(tiffs, f"MOLCOPA_{tid}.tif")),
            'm': rasterio.open(os.path.join(tiffs, f"MOLCOPA_{tid}_mcm_count.tif"))}
    srcs.update({s: rasterio.open(p) for s, p in labels.items()})
    molca_path = os.path.join(job['molca_tiffs'], f"MOLCA_{tid}_F.tif") if job['molca_tiffs'] else None
    if molca_path and os.path.exists(molca_path):
        srcs['molca'] = rasterio.open(molca_path)
        if srcs['molca'].shape != srcs['v'].shape:
            srcs.pop('molca').close()
    H, W = srcs['v'].shape
    if srcs['v'].count != len(CODES):
        raise ValueError(f"{tid}: {srcs['v'].count} bands, expected {len(CODES)}")
    desc = srcs['v'].descriptions
    if all(desc) and [d.split(f"MOLCOPA_{tid}_", 1)[-1] for d in desc] != BAND_CLASSES:
        raise ValueError(f"{tid}: band order {desc} differs from {BAND_CLASSES}")
    pixel_size = float(abs(srcs['v'].transform.a))

    checks = Counter()        # name -> agreeing pixels; name + '#' -> checked pixels

    def check(name, agree, where=None):
        if where is not None:
            agree = agree[where]
        checks[name] += int(agree.sum())
        checks[name + '#'] += int(agree.size)

    anchor = np.zeros((H, W), dtype=bool)
    kind = np.zeros((H, W), dtype=np.uint8)
    label_n = np.full((H, W), NODATA, dtype=np.uint8)
    maj = np.full((H, W), NODATA, dtype=np.uint8)
    anchors_by_class = np.zeros(len(CODES) + 1, dtype=np.int64)       # last = code not in the legend
    majority_nd_by_class = np.zeros(len(CODES) + 1, dtype=np.int64)
    m_hist = np.zeros((2, MAX_M + 1), dtype=np.int64)                  # anchors, NoData
    margin_hist = np.zeros(MAX_M + 1, dtype=np.int64)
    m_margin = np.zeros((MAX_M + 1) ** 2, dtype=np.int64)
    pattern_codes, pattern_counts = [], []
    clipped = 0

    block = job['block_rows']
    for r0 in range(0, H, block):
        win = Window(0, r0, W, min(block, H - r0))
        v = srcs['v'].read(window=win).astype(np.float64)
        v[(v == NODATA) | ~np.isfinite(v)] = 0
        m = srcs['m'].read(1, window=win).astype(np.int64)
        m[m == NODATA] = 0
        c_float = m[None] * v
        c = np.rint(c_float).astype(np.int64)
        votes = c.sum(0)
        cmax = c.max(0)
        arg = c.argmax(0)
        argcode = CODES[arg]
        has_votes = votes > 0
        check('c = m*v is integer (pixels with votes)', (np.abs(c_float - c) < 1e-3).all(0), has_votes)

        lab = {s: srcs[s].read(1, window=win) for s in strategies}
        n_rule = strategy_rule('N')(m, cmax) & has_votes
        a = lab['N'] != NODATA if 'N' in lab else n_rule
        for s in strategies:
            if rules[s] is None:
                continue
            defined = lab[s] != NODATA
            check(f'{s}: labelled <=> rule', defined == (rules[s](m, cmax) & has_votes))
            check(f'{s}: label = most voted class', lab[s] == argcode, defined)
        if 'molca' in srcs:
            mo = srcs['molca'].read(1, window=win)
            check('label N = MOLCA', (mo == NODATA) == ~a)
            check('label N = MOLCA (value)', mo == lab.get('N', argcode), a & (mo != NODATA))

        n_classes = (c > 0).sum(0)
        k = np.full(m.shape, KINDS.index('disagree'), dtype=np.uint8)
        k[(m >= 2) & has_votes & (n_classes == 1)] = KINDS.index('one_class_left')
        k[(m == 1) & has_votes] = KINDS.index('single_map')
        k[(m > 0) & ~has_votes] = KINDS.index('all_removed')
        k[m == 0] = KINDS.index('no_map')
        k[a] = KINDS.index('anchor')
        rows = slice(r0, r0 + win.height)
        anchor[rows], kind[rows] = a, k
        ln = lab['N'] if 'N' in lab else np.where(a, argcode, NODATA).astype(np.uint8)
        label_n[rows] = ln
        mj = lab['Majority_3_0'] if 'Majority_3_0' in lab else \
            np.where((m >= 3) & has_votes, argcode, NODATA).astype(np.uint8)
        maj[rows] = mj

        idx = CODE_TO_IDX[ln[a]]
        anchors_by_class += np.bincount(np.where(idx < 0, len(CODES), idx), minlength=len(CODES) + 1)
        nd = ~a
        mj_nd = mj[nd & (mj != NODATA)]
        idx = CODE_TO_IDX[mj_nd]
        majority_nd_by_class += np.bincount(np.where(idx < 0, len(CODES), idx), minlength=len(CODES) + 1)

        mc = np.minimum(m, MAX_M)
        m_hist[0] += np.bincount(mc[a], minlength=MAX_M + 1)
        m_hist[1] += np.bincount(mc[nd], minlength=MAX_M + 1)
        top2 = -np.partition(-c, 1, axis=0)[:2]
        margin = np.minimum(top2[0] - top2[1], MAX_M)
        sel = nd & has_votes
        margin_hist += np.bincount(margin[sel], minlength=MAX_M + 1)
        m_margin += np.bincount(mc[sel] * (MAX_M + 1) + margin[sel], minlength=(MAX_M + 1) ** 2)

        cn = c[:, nd]
        clipped += int((cn > 2 ** VOTE_BITS - 1).any(0).sum() + (m[nd] > MAX_M).sum())
        code = mc[nd].astype(np.int64) << (VOTE_BITS * len(CODES))
        for b in range(len(CODES)):
            code |= np.minimum(cn[b], 2 ** VOTE_BITS - 1) << (VOTE_BITS * b)
        u, n = np.unique(code, return_counts=True)
        pattern_codes.append(u)
        pattern_counts.append(n)

    for s in srcs.values():
        s.close()

    pc = pd.Series(np.concatenate(pattern_counts)).groupby(np.concatenate(pattern_codes)).sum() \
        if pattern_codes else pd.Series(dtype=np.int64)
    pc = pc.sort_values(ascending=False, kind='stable')
    top = pc.iloc[:TOP_PATTERNS_PER_TILE]
    spatial, dist_hist, dist = spatial_stats(anchor, kind, pixel_size)
    composition = np.bincount(kind.ravel(), minlength=len(KINDS)).astype(np.int64)

    f = max(1, H // job['thumb_size'])
    thumbs = dict(
        thumb_label=mode_downsample(label_n, f, list(CODES) + [NODATA]),
        thumb_majority=mode_downsample(maj, f, list(CODES) + [NODATA]),
        thumb_kind=mode_downsample(kind, f, list(range(len(KINDS)))),
        thumb_dist=mean_downsample(dist, f),
    )
    names = sorted(n for n in checks if not n.endswith('#'))
    return dict(
        meta=dict(job, pixel_size=pixel_size, shape=[H, W], strategies=strategies, thumb_factor=f,
                  patterns_unique=int(len(pc)), patterns_clipped=clipped, **{k: v for k, v in spatial.items()
                                                                             if k in ('n_patches', 'max_patch')}),
        check_names=np.array(names), check_counts=np.array([[checks[n], checks[n + '#']] for n in names]),
        composition=composition, anchors_by_class=anchors_by_class, majority_nd_by_class=majority_nd_by_class,
        m_hist=m_hist, margin_hist=margin_hist, m_margin=m_margin,
        pattern_codes=top.index.to_numpy(np.int64), pattern_counts=top.to_numpy(np.int64),
        patch_pixels=spatial['patch_pixels'], patch_count=spatial['patch_count'], dist_hist=dist_hist, **thumbs,
    )


def analyze_molca_tile(job):
    with rasterio.open(os.path.join(job['tiffs'], f"MOLCA_{job['tid']}_F.tif")) as src:
        label = src.read(1)
        nodata = src.nodata
        pixel_size = float(abs(src.transform.a))
    anchor = label != NODATA
    if nodata is not None and nodata != NODATA:
        anchor &= label != nodata
    kind = np.where(anchor, 0, KINDS.index('nodata')).astype(np.uint8)
    idx = CODE_TO_IDX[label[anchor]]
    anchors_by_class = np.bincount(np.where(idx < 0, len(CODES), idx), minlength=len(CODES) + 1)
    spatial, dist_hist, dist = spatial_stats(anchor, kind, pixel_size)
    H, W = label.shape
    f = max(1, H // job['thumb_size'])
    label = np.where(anchor, label, NODATA).astype(np.uint8)
    return dict(
        meta=dict(job, pixel_size=pixel_size, shape=[H, W], strategies=[], thumb_factor=f,
                  n_patches=spatial['n_patches'], max_patch=spatial['max_patch']),
        composition=np.bincount(kind.ravel(), minlength=len(KINDS)).astype(np.int64),
        anchors_by_class=anchors_by_class, patch_pixels=spatial['patch_pixels'],
        patch_count=spatial['patch_count'], dist_hist=dist_hist,
        thumb_label=mode_downsample(label, f, list(CODES) + [NODATA]),
        thumb_kind=mode_downsample(kind, f, [0, KINDS.index('nodata')]),
        thumb_dist=mean_downsample(dist, f),
    )


def run_tile(job):
    try:
        res = analyze_molcopa_tile(job) if job['product'] == 'MOLCOPA' else analyze_molca_tile(job)
        res['meta'] = np.array(json.dumps(res['meta']))
        out = Path(job['out'])
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(out.stem + '.tmp.npz')
        np.savez_compressed(tmp, **res)
        os.replace(tmp, out)
        return job, None
    except Exception:
        return job, traceback.format_exc()


def run_tiles(args):
    jobs = tile_jobs(args)
    print(f"{len(jobs)} tiles to analyse with {args.workers} workers")
    failed = []
    with Pool(args.workers) as pool:
        for i, (job, err) in enumerate(pool.imap_unordered(run_tile, jobs), 1):
            tag = f"[{i}/{len(jobs)}] {job['product']} {job['region']} {job['year']} {job['tid']}"
            if err:
                failed.append(job)
                print(f"{tag} FAILED\n{err}", flush=True)
            else:
                print(f"{tag} done", flush=True)
    if failed:
        print(f"{len(failed)} tiles failed: " + ', '.join(f"{j['product']}/{j['region']}_{j['year']}/{j['tid']}"
                                                          for j in failed))
    return failed


# ------------------------------------------------------------------ aggregation ----

def load_tiles(out_dir):
    tiles = []
    for path in sorted((Path(out_dir) / 'tiles').glob('*/*/*.npz')):
        if path.name.endswith('.tmp.npz'):
            continue
        with np.load(path) as z:
            t = {k: z[k] for k in z.files}
        t['meta'] = json.loads(str(t['meta']))
        tiles.append(t)
    return tiles


def decode_pattern(code):
    m = code >> (VOTE_BITS * len(CODES))
    c = [(code >> (VOTE_BITS * b)) & (2 ** VOTE_BITS - 1) for b in range(len(CODES))]
    order = sorted((b for b in range(len(CODES)) if c[b] > 0), key=lambda b: -c[b])
    votes = ' + '.join(f"{CLASS_NAMES[b]}:{c[b]}" for b in order)
    return f"{votes or 'no votes'} (m={m})", int(m), int(sum(c))


def group_keys(tiles):
    """[(product, region, year, tiles)] for every region and for all regions, per product and year."""
    groups = {}
    for t in tiles:
        m = t['meta']
        groups.setdefault((m['product'], m['region'], m['year']), []).append(t)
        groups.setdefault((m['product'], ALL_REGIONS, m['year']), []).append(t)
    return [(p, r, y, ts) for (p, r, y), ts in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][2],
                                                                                      kv[0][1] == ALL_REGIONS,
                                                                                      kv[0][1]))]


def total(ts, key):
    arrays = [t[key] for t in ts if key in t]
    return np.sum(arrays, axis=0) if arrays else None


def tile_summary(tiles):
    rows = []
    for t in tiles:
        m = t['meta']
        comp = t['composition']
        pixels = int(comp.sum())
        dist_all = t['dist_hist'][1:].sum(0)
        row = dict(product=m['product'], processing=m['processing'], region=m['region'], year=m['year'],
                   tid=m['tid'], pixel_size_m=m['pixel_size'], pixels=pixels,
                   anchor_ratio=comp[0] / pixels, nodata_ratio=1 - comp[0] / pixels,
                   **{f'pixels_{k}': int(comp[i]) for i, k in enumerate(KINDS)},
                   n_patches=m['n_patches'], max_patch_px=m['max_patch'],
                   no_anchor=bool(comp[0] == 0),
                   median_distance_m=hist_quantile(dist_all, 0.5), p90_distance_m=hist_quantile(dist_all, 0.9))
        if m['product'] == 'MOLCOPA':
            mh = t['m_hist']
            row.update(mean_m_anchor=weighted_mean(mh[0]), mean_m_nodata=weighted_mean(mh[1]),
                       patterns_unique=m['patterns_unique'], patterns_clipped=m['patterns_clipped'],
                       patterns_kept_share=t['pattern_counts'].sum() / max(comp[1:].sum(), 1),
                       has_molca=any('MOLCA' in str(n) for n in t['check_names']))
        rows.append(row)
    return pd.DataFrame(rows)


def weighted_mean(hist):
    n = hist.sum()
    return float((np.arange(len(hist)) * hist).sum() / n) if n else np.nan


def hist_quantile(hist, q):
    """Upper bin edge (m) at which the cumulative share reaches q; inf when it is in the 'no anchor' bin."""
    n = hist.sum()
    if not n:
        return np.nan
    i = int(np.searchsorted(np.cumsum(hist) / n, q))
    return float(DIST_EDGES[min(i + 1, len(DIST_EDGES) - 1)])


def aggregate_tables(tiles):
    out = {k: [] for k in ('rule_checks', 'nodata_composition', 'class_counts', 'votes_hist', 'margin_hist',
                           'margin_by_votes', 'vote_patterns', 'patch_size_hist', 'distance_hist',
                           'distance_summary')}
    for product, region, year, ts in group_keys(tiles):
        key = dict(product=product, region=region, year=year)
        pixel_sizes = sorted({t['meta']['pixel_size'] for t in ts})
        processing = '/'.join(sorted({t['meta']['processing'] for t in ts}))
        comp = total(ts, 'composition')
        pixels, nodata = int(comp.sum()), int(comp[1:].sum())
        for i, k in enumerate(KINDS):
            if product == 'MOLCA' and k not in ('anchor', 'nodata'):
                continue
            if product == 'MOLCOPA' and k == 'nodata':
                continue
            out['nodata_composition'].append(dict(
                **key, processing=processing, pixel_size_m='/'.join(f'{p:g}' for p in pixel_sizes),
                tiles=len(ts), pixels=pixels, kind=k, kind_label=KIND_LABELS[k], kind_pixels=int(comp[i]),
                share_of_total=comp[i] / pixels, share_of_nodata=comp[i] / nodata if i and nodata else np.nan))

        abc = total(ts, 'anchors_by_class')
        mnd = total(ts, 'majority_nd_by_class')
        for b, name in enumerate(CLASS_NAMES + ['Other code']):
            row = dict(**key, cls=name, anchors=int(abc[b]), anchor_share=abc[b] / max(abc.sum(), 1))
            if mnd is not None:
                row.update(majority_on_nodata=int(mnd[b]), majority_on_nodata_share=mnd[b] / max(nodata, 1))
            out['class_counts'].append(row)

        pp, pn = total(ts, 'patch_pixels'), total(ts, 'patch_count')
        for b in range(PATCH_BINS):
            if pn[b]:
                out['patch_size_hist'].append(dict(**key, size_min_px=2 ** b, size_max_px=2 ** (b + 1) - 1,
                                                   patches=int(pn[b]), pixels=int(pp[b]),
                                                   pixel_share=pp[b] / max(pp.sum(), 1)))
        dh = total(ts, 'dist_hist')
        kinds = ['all'] + [k for k in NODATA_KINDS if dh[KINDS.index(k)].sum()]
        for k in kinds:
            h = dh[1:].sum(0) if k == 'all' else dh[KINDS.index(k)]
            cum = np.cumsum(h) / max(h.sum(), 1)
            for b in np.flatnonzero(h):
                out['distance_hist'].append(dict(**key, kind=k, bin_lo_m=DIST_EDGES[b], bin_hi_m=DIST_EDGES[b + 1],
                                                 pixels=int(h[b]), share=h[b] / h.sum(), cum_share=cum[b]))
            within = {f'share_within_{d}m': h[:np.searchsorted(DIST_EDGES, d, side='right') - 1].sum() / max(h.sum(), 1)
                      for d in (30, 100, 300, 1000)}
            out['distance_summary'].append(dict(
                **key, kind=k, pixels=int(h.sum()), p50_m=hist_quantile(h, 0.5), p90_m=hist_quantile(h, 0.9),
                p99_m=hist_quantile(h, 0.99), share_no_anchor_in_tile=h[-1] / max(h.sum(), 1), **within))

        if product != 'MOLCOPA':
            continue
        cc = {}
        for t in ts:
            for n, (agree, checked) in zip(t['check_names'], t['check_counts']):
                a, c = cc.get(str(n), (0, 0))
                cc[str(n)] = (a + int(agree), c + int(checked))
        for n, (a, c) in cc.items():
            out['rule_checks'].append(dict(**key, check=n, agree=a, checked=c, rate=a / c if c else np.nan))
        mh = total(ts, 'm_hist')
        for mi in np.flatnonzero(mh.sum(0)):
            out['votes_hist'].append(dict(**key, m=int(mi), anchors=int(mh[0, mi]), nodata=int(mh[1, mi]),
                                          anchor_share=mh[0, mi] / max(mh[0].sum(), 1),
                                          nodata_share=mh[1, mi] / max(mh[1].sum(), 1)))
        mg = total(ts, 'margin_hist')
        for d in np.flatnonzero(mg):
            out['margin_hist'].append(dict(**key, margin=int(d), pixels=int(mg[d]), share=mg[d] / mg.sum()))
        mm = total(ts, 'm_margin').reshape(MAX_M + 1, MAX_M + 1)
        for mi, d in zip(*np.nonzero(mm)):
            out['margin_by_votes'].append(dict(**key, m=int(mi), margin=int(d), pixels=int(mm[mi, d]),
                                               share=mm[mi, d] / mm.sum(), share_within_m=mm[mi, d] / mm[mi].sum()))
        pat = pd.Series(np.concatenate([t['pattern_counts'] for t in ts])).groupby(
            np.concatenate([t['pattern_codes'] for t in ts])).sum().sort_values(ascending=False, kind='stable')
        complete = all(t['meta']['patterns_unique'] <= TOP_PATTERNS_PER_TILE for t in ts)
        for rank, (code, n) in enumerate(pat.iloc[:50].items(), 1):
            text, m_, votes = decode_pattern(int(code))
            out['vote_patterns'].append(dict(**key, rank=rank, pattern=text, m=m_, votes_left=votes, pixels=int(n),
                                             share_of_nodata=n / max(nodata, 1), counts_complete=complete))
    return {k: pd.DataFrame(v) for k, v in out.items()}


# ------------------------------------------------------------------ figures ----

def scope_label(region):
    return 'All regions' if region == ALL_REGIONS else region_name(region)


def fig_name(name, product, region, year):
    return f"{name}_{product}_{region}_{year}"


def panel_grid(n, w=4.2, h=3.2, ncols=4):
    ncols = min(ncols, n)
    nrows = int(np.ceil(n / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(w * ncols, h * nrows), squeeze=False)
    for ax in axes.ravel()[n:]:
        ax.set_visible(False)
    return fig, axes.ravel()[:n]


def scopes(df, product, year):
    """Regions of a product / year, followed by all_regions."""
    d = df[(df['product'] == product) & (df['year'] == year)]
    regions = sorted(r for r in d['region'].unique() if r != ALL_REGIONS)
    return regions + ([ALL_REGIONS] if ALL_REGIONS in set(d['region']) else [])


def per_scope(plot_one, df, name, out_dir, title, panel_w=4.2, panel_h=3.2, **kw):
    """One figure per product x region x year (one panel) and one for all regions (a panel per region + pooled)."""
    for (product, year), _ in df.groupby(['product', 'year']):
        regions = scopes(df, product, year)
        for region in regions:
            panels = [region] if region != ALL_REGIONS else regions
            fig, axes = panel_grid(len(panels), panel_w, panel_h)
            for ax, r in zip(axes, panels):
                d = df[(df['product'] == product) & (df['year'] == year) & (df['region'] == r)]
                plot_one(ax, d, **kw)
                ax.set_title(scope_label(r) + (' (pooled)' if r == ALL_REGIONS and len(panels) > 1 else ''),
                             fontsize=10, loc='left')
            fig.suptitle(f"{title} - {product} {year}" + ('' if region == ALL_REGIONS else f", {region_name(region)}"),
                         x=0.01, ha='left', fontsize=11)
            fig.tight_layout()
            save(fig, out_dir, fig_name(name, product, region, year))


def plot_rule_checks(checks, out_dir, data_dir):
    if checks.empty:
        return
    save_data(checks, data_dir, 'rule_checks')
    for year, d in checks.groupby('year'):
        t = d.pivot(index='check', columns='region', values='rate')
        cols = [c for c in t.columns if c != ALL_REGIONS] + [ALL_REGIONS]
        t = t[cols]
        fig, ax = plt.subplots(figsize=(1.6 * len(cols) + 4, 0.32 * len(t) + 1.2))
        cmap = ListedColormap(['#e34948', '#eda100', '#cde2fb'])
        vals = t.values
        cls = np.where(np.isnan(vals), np.nan, np.where(vals >= 1 - 1e-9, 2, np.where(vals >= 0.999, 1, 0)))
        ax.imshow(cls, cmap=cmap, vmin=-0.5, vmax=2.5, aspect='auto')
        for i in range(vals.shape[0]):
            for j in range(vals.shape[1]):
                txt = '–' if np.isnan(vals[i, j]) else ('1' if vals[i, j] == 1 else f'{vals[i, j]:.6f}')
                ax.text(j, i, txt, ha='center', va='center', fontsize=8, color=INK)
        ax.set_xticks(range(len(cols)), [scope_label(c) for c in cols])
        ax.set_yticks(range(len(t)), t.index, fontsize=8)
        style_axes(ax)
        ax.set_title(f"Rule checks - MOLCOPA {year}: share of pixels that follow the rule (blue = all)",
                     loc='left', fontsize=11)
        add_note(fig, "'labelled <=> rule': the label band has a value exactly where the strategy rule holds; "
                      "'label = most voted class': ties go to the first class in band order.")
        save(fig, out_dir, f"rule_checks_MOLCOPA_all_regions_{year}")


def draw_composition_bars(ax, rows, labels, kinds):
    left = np.zeros(len(rows))
    for k in kinds:
        vals = np.array([r.get(k, 0.0) for r in rows])
        ax.barh(range(len(rows)), vals, left=left, color=KIND_COLORS[k], label=KIND_LABELS[k], height=0.75)
        for i, (l, v) in enumerate(zip(left, vals)):
            if v >= 0.08:
                ax.text(l + v / 2, i, f'{v:.0%}', ha='center', va='center', fontsize=7,
                        color='white' if k in ('anchor', 'no_map', 'all_removed') else INK)
        left += vals
    ax.set_yticks(range(len(rows)), labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(PercentFormatter(1.0))
    style_axes(ax)


def plot_composition(comp, tiles_df, out_dir, data_dir):
    save_data(comp, data_dir, 'nodata_composition')
    shares = comp.pivot_table(index=['product', 'region', 'year'], columns='kind', values='share_of_total').fillna(0)
    for (product, year), _ in comp.groupby(['product', 'year']):
        kinds = [k for k in KINDS if k in shares.columns and shares.loc[product].xs(year, level='year')[k].sum() > 0]
        regions = scopes(comp, product, year)
        for region in regions:
            if region == ALL_REGIONS:
                rows = [shares.loc[(product, r, year)].to_dict() for r in regions]
                labels = [scope_label(r) for r in regions]
            else:
                td = tiles_df[(tiles_df['product'] == product) & (tiles_df['region'] == region) &
                              (tiles_df['year'] == year)].sort_values('nodata_ratio')
                rows = [shares.loc[(product, region, year)].to_dict()] + [
                    {k: t[f'pixels_{k}'] / t['pixels'] for k in kinds} for _, t in td.iterrows()]
                labels = [f'{region_name(region)} (pooled)'] + td['tid'].tolist()
            fig, ax = plt.subplots(figsize=(9, 0.26 * len(rows) + 1.6))
            draw_composition_bars(ax, rows, labels, kinds)
            if region != ALL_REGIONS:
                ax.axhline(0.5, color=INK_2, lw=0.8)
            ax.legend(ncol=min(len(kinds), 3), fontsize=8, frameon=False, loc='upper left', bbox_to_anchor=(0, -0.04))
            ax.set_title(f"Anchors and NoData types - {product} {year}, {scope_label(region)}"
                         + ('' if region == ALL_REGIONS else ' (pooled, then tiles by NoData ratio)'),
                         loc='left', fontsize=11)
            fig.tight_layout()
            save(fig, out_dir, fig_name('nodata_composition', product, region, year))

    # overview over the years: one panel per region + all regions, one bar per year
    for product, d in comp.groupby('product'):
        regions = sorted(r for r in d['region'].unique() if r != ALL_REGIONS) + [ALL_REGIONS]
        years = sorted(d['year'].unique())
        kinds = [k for k in KINDS if k in shares.columns and shares.loc[product][k].sum() > 0]
        fig, axes = panel_grid(len(regions), 4.6, 0.32 * len(years) + 1.3, ncols=2)
        for ax, r in zip(axes, regions):
            ys = [y for y in years if (product, r, y) in shares.index]
            sizes = d[d['region'] == r].groupby('year')['pixel_size_m'].first()
            draw_composition_bars(ax, [shares.loc[(product, r, y)].to_dict() for y in ys],
                                  [f"{y} ({sizes[y]} m)" for y in ys], kinds)
            ax.set_title(scope_label(r), loc='left', fontsize=10)
        axes[-1].legend(ncol=3, fontsize=8, frameon=False, loc='upper left', bbox_to_anchor=(0, -0.08))
        fig.suptitle(f"Anchors and NoData types per year - {product}", x=0.01, ha='left', fontsize=11)
        fig.tight_layout()
        save(fig, out_dir, f"nodata_composition_overview_{product}")


def plot_tile_ratios(tiles_df, comp, out_dir, data_dir):
    rng = np.random.default_rng(0)
    for product, d in tiles_df.groupby('product'):
        regions = sorted(d['region'].unique())
        years = sorted(d['year'].unique())
        fig, axes = panel_grid(len(regions), 0.55 * len(years) + 2.5, 3.4, ncols=3)
        data = []
        for ax, r in zip(axes, regions):
            for i, y in enumerate(years):
                v = d[(d['region'] == r) & (d['year'] == y)]['nodata_ratio'].to_numpy()
                if not len(v):
                    continue
                q = np.quantile(v, [0.1, 0.25, 0.5, 0.75, 0.9])
                ax.vlines(i, q[0], q[4], color=AXIS_COLOR, lw=1)
                ax.add_patch(plt.Rectangle((i - 0.25, q[1]), 0.5, q[3] - q[1], color=SEQUENTIAL_BLUE[0], zorder=1))
                ax.hlines(q[2], i - 0.25, i + 0.25, color=INK, lw=1.2, zorder=3)
                ax.scatter(i + rng.uniform(-0.18, 0.18, len(v)), v, s=6, color=CATEGORICAL[0], alpha=0.6, zorder=2)
                pooled = comp[(comp['product'] == product) & (comp['region'] == r) & (comp['year'] == y) &
                              (comp['kind'] == 'anchor')]['share_of_total']
                ax.scatter(i, 1 - pooled.iloc[0], marker='D', s=28, color=CATEGORICAL[1], zorder=4)
                data.append(dict(product=product, region=r, year=y, tiles=len(v), pooled_nodata_ratio=1 - pooled.iloc[0],
                                 **{f'tile_p{int(p * 100)}': x for p, x in zip([0.1, 0.25, 0.5, 0.75, 0.9], q)}))
            ax.set_xticks(range(len(years)), years, rotation=45 if len(years) > 4 else 0)
            ax.set_ylim(0, 1)
            ax.yaxis.set_major_formatter(PercentFormatter(1.0))
            ax.grid(axis='y', color=GRID, lw=0.6)
            style_axes(ax)
            ax.set_title(region_name(r), loc='left', fontsize=10)
        axes[0].set_ylabel('NoData share of the tile')
        fig.suptitle(f"NoData ratio per tile - {product} (dots: tiles; box p25-p75, whiskers p10-p90, "
                     f"line median; diamond: pooled)", x=0.01, ha='left', fontsize=11)
        fig.tight_layout()
        save(fig, out_dir, f"nodata_ratio_tiles_{product}")
        save_data(pd.DataFrame(data), data_dir, f"nodata_ratio_tiles_{product}")
    save_data(tiles_df[['product', 'processing', 'region', 'year', 'tid', 'pixels', 'nodata_ratio']], data_dir,
              'nodata_ratio_tiles')


AXIS_COLOR = "#c3c2b7"


def draw_class_shares(ax, d):
    d = d[(d['anchors'] > 0) | (d.get('majority_on_nodata', pd.Series(0, index=d.index)).fillna(0) > 0)]
    d = d.sort_values('anchor_share')
    y = np.arange(len(d))
    has_maj = 'majority_on_nodata_share' in d and d['majority_on_nodata_share'].notna().any()
    h = 0.4 if has_maj else 0.7
    ax.barh(y + (h / 2 if has_maj else 0), d['anchor_share'], height=h, color=CATEGORICAL[0], label='anchors')
    if has_maj:
        ax.barh(y - h / 2, d['majority_on_nodata_share'], height=h, color=CATEGORICAL[1],
                label='Majority (0) on NoData')
    ax.set_yticks(y, d['cls'], fontsize=8)
    ax.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.grid(axis='x', color=GRID, lw=0.6)
    style_axes(ax)
    ax.legend(fontsize=7, frameon=False, loc='lower right')


def draw_votes(ax, d):
    ax.bar(d['m'] - 0.2, d['anchor_share'], width=0.4, color=CATEGORICAL[0], label='anchors')
    ax.bar(d['m'] + 0.2, d['nodata_share'], width=0.4, color=CATEGORICAL[1], label='NoData')
    ax.set_xlabel('total votes m (multi-class maps)')
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.grid(axis='y', color=GRID, lw=0.6)
    style_axes(ax)
    ax.legend(fontsize=7, frameon=False)


def draw_margin(ax, d):
    ax.bar(d['margin'], d['share'], color=CATEGORICAL[1])
    for m, s in zip(d['margin'], d['share']):
        if s >= 0.02:
            ax.text(m, s, f'{s:.0%}', ha='center', va='bottom', fontsize=7, color=INK_2)
    ax.set_xlabel('vote margin: top - second votes')
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.grid(axis='y', color=GRID, lw=0.6)
    style_axes(ax)


def draw_margin_by_votes(ax, d):
    if d.empty:
        return
    t = d.pivot(index='m', columns='margin', values='share_within_m').fillna(0)
    t = t.reindex(columns=range(0, int(t.columns.max()) + 1), fill_value=0)
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list('blue', [SURFACE] + SEQUENTIAL_BLUE)
    ax.imshow(t.values, cmap=cmap, vmin=0, vmax=1, aspect='auto', origin='lower')
    for i in range(t.shape[0]):
        for j in range(t.shape[1]):
            if t.values[i, j] >= 0.005:
                ax.text(j, i, f'{t.values[i, j]:.0%}', ha='center', va='center', fontsize=6,
                        color='white' if t.values[i, j] > 0.55 else INK)
    ax.set_yticks(range(len(t)), t.index)
    ax.set_xticks(range(t.shape[1]), t.columns)
    ax.set_xlabel('vote margin')
    ax.set_ylabel('total votes m')
    style_axes(ax)


def draw_patterns(ax, d, n=15):
    d = d.sort_values('rank').head(n)
    y = np.arange(len(d))
    ax.barh(y, d['share_of_nodata'], color=CATEGORICAL[1])
    ax.set_yticks(y, d['pattern'], fontsize=7)
    ax.invert_yaxis()
    ax.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=1))
    ax.grid(axis='x', color=GRID, lw=0.6)
    style_axes(ax)


def draw_patch_sizes(ax, d):
    ax.bar(np.log2(d['size_min_px']), d['pixel_share'], width=0.85, align='edge', color=CATEGORICAL[0])
    ticks = np.arange(0, PATCH_BINS, 3)
    ax.set_xticks(ticks, [f'$2^{{{t}}}$' for t in ticks], fontsize=8)
    ax.set_xlim(0, max(np.log2(d['size_max_px'].max() + 1), 4) + 0.5 if len(d) else 4)
    ax.set_xlabel('patch size (pixels)')
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.grid(axis='y', color=GRID, lw=0.6)
    style_axes(ax)


def draw_distance(ax, d, by='kind'):
    finite = d[np.isfinite(d['bin_hi_m'])]
    for i, (k, g) in enumerate(finite.groupby(by, sort=False)):
        color = INK if k in ('all', ALL_REGIONS) else KIND_COLORS.get(k, CATEGORICAL[i % len(CATEGORICAL)])
        label = KIND_LABELS.get(k, scope_label(k)) if k != 'all' else 'all NoData'
        ax.step(np.r_[g['bin_lo_m'].iloc[0], g['bin_hi_m']], np.r_[0, g['cum_share']], where='post', color=color,
                lw=2 if k in ('all', ALL_REGIONS) else 1.2, label=label)
    ax.set_xscale('log')
    ax.set_xlabel('distance to the nearest anchor (m)')
    ax.set_ylim(0, 1)
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.grid(color=GRID, lw=0.6)
    style_axes(ax)
    ax.legend(fontsize=7, frameon=False, loc='lower right')


def plot_distance(dist, out_dir, data_dir):
    save_data(dist, data_dir, 'distance_to_anchor')
    for (product, year), _ in dist.groupby(['product', 'year']):
        for region in scopes(dist, product, year):
            d = dist[(dist['product'] == product) & (dist['year'] == year)]
            fig, ax = plt.subplots(figsize=(6.4, 4))
            if region == ALL_REGIONS:  # one line per region, pooled in black
                draw_distance(ax, d[d['kind'] == 'all'], by='region')
            else:
                draw_distance(ax, d[d['region'] == region])
            ax.set_title(f"Distance of NoData pixels to the nearest anchor (cumulative) - {product} {year}, "
                         f"{scope_label(region)}", loc='left', fontsize=10)
            add_note(fig, "Pixels in tiles without any anchor are infinitely far and are not reached by the curves.")
            fig.tight_layout()
            save(fig, out_dir, fig_name('distance_to_anchor', product, region, year))


def class_map_rgb(arr):
    rgb = np.ones(arr.shape + (3,))
    for code, name in zip(CODES, CLASS_NAMES):
        rgb[arr == code] = matplotlib.colors.to_rgb(LEGEND_COLORS.get(name, MUTED))
    return rgb


def plot_examples(tiles, tiles_df, out_dir, data_dir):
    rows = []
    for (product, region, year), td in tiles_df.groupby(['product', 'region', 'year']):
        td = td.sort_values('nodata_ratio')
        picks = {'median NoData': td.iloc[(len(td) - 1) // 2]['tid'], 'most NoData': td.iloc[-1]['tid']}
        if len(set(picks.values())) == 1:
            picks = {'only tile': td.iloc[0]['tid']}
        panels = ['label', 'majority', 'kind', 'dist'] if product == 'MOLCOPA' else ['label', 'kind', 'dist']
        fig, axes = plt.subplots(len(picks), len(panels), figsize=(3.3 * len(panels), 3.4 * len(picks)), squeeze=False)
        for i, (why, tid) in enumerate(picks.items()):
            t = next(t for t in tiles if t['meta']['tid'] == tid and t['meta']['product'] == product
                     and t['meta']['region'] == region and t['meta']['year'] == year)
            row = td[td['tid'] == tid]
            rows.append(dict(row.iloc[0][['product', 'region', 'year', 'tid', 'nodata_ratio']], selected_as=why,
                             thumb_factor=t['meta']['thumb_factor']))
            for ax, p in zip(axes[i], panels):
                if p == 'label':
                    ax.imshow(class_map_rgb(t['thumb_label']), interpolation='nearest')
                    ax.set_title(f"{tid} ({why}): label N" if product == 'MOLCOPA' else f"{tid} ({why}): MOLCA",
                                 fontsize=9, loc='left')
                elif p == 'majority':
                    ax.imshow(class_map_rgb(t['thumb_majority']), interpolation='nearest')
                    ax.set_title('Majority (0)', fontsize=9, loc='left')
                elif p == 'kind':
                    kinds = KINDS
                    cmap = ListedColormap([KIND_COLORS[k] for k in kinds])
                    ax.imshow(t['thumb_kind'], cmap=cmap, vmin=-0.5, vmax=len(kinds) - 0.5, interpolation='nearest')
                    ax.set_title(f"anchors / NoData types ({row.iloc[0]['nodata_ratio']:.0%} NoData)", fontsize=9,
                                 loc='left')
                else:
                    im = ax.imshow(t['thumb_dist'], cmap='magma', interpolation='nearest')
                    plt.colorbar(im, ax=ax, fraction=0.046, pad=0.02).set_label('m', fontsize=8)
                    ax.set_title('distance to anchor (block mean)', fontsize=9, loc='left')
                ax.axis('off')
        present = [k for k in KINDS if (product == 'MOLCOPA') != (k == 'nodata')]
        handles = [plt.Rectangle((0, 0), 1, 1, color=KIND_COLORS[k]) for k in present] + \
                  [plt.Rectangle((0, 0), 1, 1, color=LEGEND_COLORS[n]) for n in CLASS_NAMES if n in LEGEND_COLORS]
        fig.legend(handles, [KIND_LABELS[k] for k in present] + [n for n in CLASS_NAMES if n in LEGEND_COLORS],
                   ncol=6, fontsize=7, frameon=False, loc='upper left', bbox_to_anchor=(0.01, 0.0))
        fig.suptitle(f"Example tiles - {product} {year}, {region_name(region)} (thumbnails, block mode)",
                     x=0.01, ha='left', fontsize=11)
        fig.tight_layout()
        save(fig, out_dir, fig_name('example_tiles', product, region, year))
    save_data(pd.DataFrame(rows), data_dir, 'example_tiles')


def plot_all(tables, tiles, tiles_df, fig_dir):
    data_dir = fig_dir / 'data'
    with plt.rc_context(RC):
        plot_rule_checks(tables['rule_checks'], fig_dir, data_dir)
        plot_composition(tables['nodata_composition'], tiles_df, fig_dir, data_dir)
        plot_tile_ratios(tiles_df, tables['nodata_composition'], fig_dir, data_dir)
        cc = tables['class_counts']
        cc = cc[cc['cls'] != 'Other code']
        save_data(cc, data_dir, 'class_shares')
        per_scope(draw_class_shares, cc, 'class_anchor_vs_majority_on_nodata', fig_dir,
                  'Class shares: anchors vs. Majority (0) on NoData', panel_h=3.6)
        if not tables['votes_hist'].empty:
            save_data(tables['votes_hist'], data_dir, 'total_votes')
            per_scope(draw_votes, tables['votes_hist'], 'total_votes', fig_dir, 'Total votes m')
            save_data(tables['margin_hist'], data_dir, 'vote_margin')
            per_scope(draw_margin, tables['margin_hist'], 'vote_margin', fig_dir,
                      'Vote margin on NoData pixels with votes')
            save_data(tables['margin_by_votes'], data_dir, 'margin_by_votes')
            per_scope(draw_margin_by_votes, tables['margin_by_votes'], 'margin_by_votes', fig_dir,
                      'Vote margin by total votes (share within each m), NoData with votes', panel_w=5, panel_h=4)
            top = tables['vote_patterns'][tables['vote_patterns']['rank'] <= 15]
            save_data(top, data_dir, 'vote_patterns')
            per_scope(draw_patterns, top, 'vote_patterns', fig_dir, 'Top 15 vote patterns on NoData (share of NoData)',
                      panel_w=6.5, panel_h=4.2)
        save_data(tables['patch_size_hist'], data_dir, 'nodata_patch_size')
        per_scope(draw_patch_sizes, tables['patch_size_hist'], 'nodata_patch_size', fig_dir,
                  'NoData patch sizes (share of NoData pixels; patches are cut at tile borders)')
        plot_distance(tables['distance_hist'], fig_dir, data_dir)
        plot_examples(tiles, tiles_df, fig_dir, data_dir)


def run_aggregate(out_dir):
    out_dir = Path(out_dir)
    tiles = load_tiles(out_dir)
    if not tiles:
        raise SystemExit(f"No tile statistics in {out_dir / 'tiles'}")
    print(f"Aggregating {len(tiles)} tiles")
    tiles_df = tile_summary(tiles)
    tiles_df.to_csv(out_dir / 'tile_summary.csv', index=False)
    tables = aggregate_tables(tiles)
    for name, df in tables.items():
        df.to_csv(out_dir / f"{name}.csv", index=False)
        print(f"-> Saved: {out_dir / name}.csv ({len(df)} rows)")
    fig_dir = out_dir / 'figures'
    fig_dir.mkdir(parents=True, exist_ok=True)
    plot_all(tables, tiles, tiles_df, fig_dir)
    return tables, tiles_df


# ------------------------------------------------------------------ self test ----

def load_get_label_class():
    """get_label_class from molcx/molcopa.py, without importing GRASS."""
    path = os.path.join(REPO_ROOT, 'molcx', 'molcopa.py')
    tree = ast.parse(open(path).read())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'get_label_class')
    ns = {}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), path, 'exec'), ns)
    return ns['get_label_class']


def synthetic_tile(rng, H, W, n_multi=7, n_binary=3, strategies=None):
    """A tile made with the pixel loop of molcopa_generator: multi-class votes, binary removals, label bands."""
    get_label_class = load_get_label_class()
    label_codes = {c: consts.MOLCA_Label_Codes[c] for c in BAND_CLASSES}
    code_labels = {v: k for k, v in label_codes.items()}
    v = np.full((len(CODES), H, W), NODATA, dtype=np.float32)
    m_band = np.zeros((H, W), dtype=np.uint8)
    labels = {s: np.full((H, W), NODATA, dtype=np.uint8) for s in strategies}
    # spatially smooth "true" class, so that anchors and NoData form patches
    base = ndimage.zoom(rng.integers(0, 4, (H // 8 + 1, W // 8 + 1)), 8, order=0)[:H, :W]
    for r in range(H):
        for c in range(W):
            n = rng.integers(0, n_multi + 1)
            vals = [int(CODES[base[r, c]]) if rng.random() < 0.8 else int(rng.choice(CODES[:5])) for _ in range(n)]
            m_band[r, c] = n
            if n == 0:
                continue
            cnt = Counter(vals)
            prob = {cls: cnt.get(label_codes[cls], 0) / n for cls in label_codes}
            for _ in range(rng.integers(0, n_binary + 1)):
                code = int(rng.choice(CODES[:5]))
                if rng.random() < 0.5:   # Non_<class>: removes the class
                    if prob.get(code_labels[code], 0) > 0:
                        prob.pop(code_labels[code], None)
                elif prob.get(code_labels[code], 0) == 0:   # <class> without a vote: conflict
                    prob = None
                    break
            for b, cls in enumerate(label_codes):
                if prob is not None and prob.get(cls, 0) > 0:
                    v[b, r, c] = prob[cls]
            for s, conf in strategies.items():
                lc = get_label_class(prob, vals, [], label_codes, conf)
                labels[s][r, c] = lc if lc is not None else NODATA
    return v, m_band, labels


def write_tif(path, arr, dtype):
    arr = arr[None] if arr.ndim == 2 else arr
    profile = dict(driver='GTiff', height=arr.shape[1], width=arr.shape[2], count=arr.shape[0], dtype=dtype,
                   crs='EPSG:32633', transform=rasterio.transform.from_origin(500000, 5000000, 10, 10), nodata=NODATA)
    with rasterio.open(path, 'w', **profile) as dst:
        dst.write(arr.astype(dtype))


def self_test():
    global BLOCK_ROWS, THUMB_SIZE
    BLOCK_ROWS, THUMB_SIZE = 17, 20   # several blocks per tile, small thumbnails
    rng = np.random.default_rng(0)
    strategies = {'N': {'Type': 'N', 'M': 2, 'T': 1}, 'N-1': {'Type': 'N-1', 'M': 3},
                  'Majority_3_0': {'Type': 'MAJORITY', 'M': 3, 'T': 0},
                  'Majority_3_067': {'Type': 'MAJORITY', 'M': 3, 'T': 0.67},
                  'MixOAMajor_3_067': {'Type': 'MIXOAMAJOR', 'M': 3, 'T': 0.67}}
    root = Path(tempfile.mkdtemp(prefix='molcx_selftest_'))
    expected = {}
    for region in ('Testland', 'Otherland'):
        for year, proc in ((2019, 'Static'), (2024, 'Historic')):
            d = root / f'{proc}_products_processing' / 'MOLCOPA' / f'{region}_{year}_UTM' / 'Tiffs'
            d.mkdir(parents=True)
            md = root / f'{proc}_products_processing' / 'MOLCA' / f'{region}_{year}_UTM' / 'Tiffs'
            md.mkdir(parents=True)
            for tid in ('T01AAA', 'T01AAB'):
                v, m, labels = synthetic_tile(rng, 60, 48, strategies=strategies)
                write_tif(d / f'MOLCOPA_{tid}.tif', v, 'float32')
                write_tif(d / f'MOLCOPA_{tid}_mcm_count.tif', m, 'uint8')
                for s, lab in labels.items():
                    write_tif(d / f'MOLCOPA_{tid}_label_{s}.tif', lab, 'uint8')
                write_tif(md / f'MOLCA_{tid}_F.tif', labels['N'], 'uint8')
                # brute force: vote patterns and NoData types of the NoData pixels
                vv = np.where(v == NODATA, 0, v).astype(np.float64)
                c = np.rint(m[None] * vv).astype(int)
                nd = labels['N'] == NODATA
                pats = Counter((int(m[i, j]),) + tuple(c[:, i, j]) for i, j in zip(*np.nonzero(nd)))
                expected[(region, year, tid)] = dict(pats=pats, anchors=int((~nd).sum()), pixels=nd.size)
    out = root / 'out'
    inputs = [str(p) for p in sorted(root.glob('*_products_processing/*'))]
    args = argparse.Namespace(input_dirs=inputs, out_dir=str(out), workers=2, regions=None, years=None, tiles=None,
                              max_tiles_per_dataset=None, overwrite=False)
    assert not run_tiles(args), 'tile stage failed'
    tables, tiles_df = run_aggregate(out)

    rc = tables['rule_checks']
    bad = rc[rc['rate'] != 1]
    assert bad.empty, f"rule checks not all 1:\n{bad}"
    assert {'N: labelled <=> rule', 'MixOAMajor_3_067: labelled <=> rule', 'label N = MOLCA'} <= set(rc['check'])
    comp = tables['nodata_composition']
    for (p, r, y), g in comp.groupby(['product', 'region', 'year']):
        assert g['kind_pixels'].sum() == g['pixels'].iloc[0], (p, r, y)
    for t in load_tiles(out):
        meta = t['meta']
        if meta['product'] != 'MOLCOPA':
            continue
        e = expected[(meta['region'], meta['year'], meta['tid'])]
        assert t['composition'][0] == e['anchors'] and t['composition'].sum() == e['pixels']
        got = {}
        for code, n in zip(t['pattern_codes'], t['pattern_counts']):
            code = int(code)
            key = (code >> (VOTE_BITS * len(CODES)),) + tuple((code >> (VOTE_BITS * b)) & 31 for b in range(len(CODES)))
            got[key] = int(n)
        assert got == dict(e['pats']), f"vote patterns differ for {meta['tid']}"
        nd = t['composition'][1:].sum()
        assert t['m_hist'][1].sum() == nd and t['m_hist'][0].sum() == e['anchors']
        assert t['dist_hist'].sum() == nd and t['patch_pixels'].sum() == nd
        assert t['margin_hist'].sum() == t['composition'][3:6].sum()  # NoData with votes
    # region sums = all regions
    for (p, y), g in comp.groupby(['product', 'year']):
        regional = g[g['region'] != ALL_REGIONS].groupby('kind')['kind_pixels'].sum()
        pooled = g[g['region'] == ALL_REGIONS].set_index('kind')['kind_pixels']
        assert (regional.sort_index() == pooled.sort_index()).all(), (p, y)
    print(f"\nSELF TEST PASSED ({root})")


# ------------------------------------------------------------------ main ----

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--stage', choices=['all', 'tiles', 'aggregate'], default='all')
    parser.add_argument('--input_dirs', nargs='+', help='.../{Static,Historic}_products_processing/{MOLCOPA,MOLCA}')
    parser.add_argument('--out_dir', help='output folder (tile npz, CSVs, figures)')
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--regions', nargs='*', help='only these regions, e.g. Africa Amazon_Extension')
    parser.add_argument('--years', nargs='*', type=int)
    parser.add_argument('--tiles', nargs='*', help='only these tile ids')
    parser.add_argument('--max_tiles_per_dataset', type=int, help='first n tiles of each region / year (tests)')
    parser.add_argument('--overwrite', action='store_true', help='recompute tiles whose npz exists')
    parser.add_argument('--self_test', action='store_true', help='run on synthetic tiles and check the results')
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if not args.out_dir or (args.stage != 'aggregate' and not args.input_dirs):
        parser.error('--out_dir and --input_dirs are required')
    failed = []
    if args.stage in ('all', 'tiles'):
        failed = run_tiles(args)
    if args.stage in ('all', 'aggregate'):
        run_aggregate(args.out_dir)
    if failed:
        sys.exit(1)


if __name__ == '__main__':
    main()
