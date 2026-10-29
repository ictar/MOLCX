#!/usr/bin/env python
"""
Choose the MOLCOPA strategy that complements N as reference for benchmarking CCI HRLC: knee rule.
The main rule is the weight sweep of select_molcopa_strategy_mcda.py; this knee rule is its cross-check.

N (all maps agree) is always kept: it is the most accurate strategy but covers too little. The
complementary strategy M* is chosen with a threshold-free rule, using only MOLCOPA's own quality
against independent samples (never the agreement with CCI, which would be circular):

  per case (region x validation set, one year, VALIDATION split):
    1. strategies giving the same map are merged (same raster coverage within 0.1 pp and the same
       validation OA and sample count); N wins a tie, then the order of THRESHOLD_ORDER;
    2. dominated strategies are dropped (another one has >= coverage and >= OA, one of them >);
    3. the knee is the non-dominated strategy farthest above the straight line from N to
       Majority (0) in the (coverage, OA) plane, both on 0-1: the maximum distance to the chord
       between the two extreme strategies (Das 1999), the core of Kneedle (Satopaa et al. 2011);
  4. M* = the strategy that is the knee in most cases; ties go to the larger mean coverage;
  5. robustness: the validation samples are bootstrapped and steps 2-4 are redone; the share of
     replicates that pick each strategy is reported.

Validation split: the 'validation' rows of threshold_metrics.csv when the evaluation made one.
When it did not (--test-size 1: only 'test' rows), the split evaluate_molcopa_threshold.py makes by
default is reproduced on samples_full_with_pred.geojson (stratified 70 / 30, random_state 42): the
70% part selects, the 30% part is reported as test. The OA of all samples is first checked against
the 'test' rows, which also identifies the reference label column.

Cross-check: steps 2-5 are repeated with macro-F1 instead of OA (columns / figures with '_f1'):
the mean F1 over the case's classes with >= 20 validation samples under Majority (0), each class
weighted equally, counting a class for a strategy only while it still has reference samples there.
It tests whether the choice is carried by the dominant classes.

Diagnostics (not used in the decision): class-composition distance to Majority (0) (total
variation distance of the class shares of the mapped area) and the lowest MOLCOPA UA among the main
classes. The TEST split OA is reported for N and M*.

Outputs in --out_dir: strategy_selection_cases.csv, strategy_selection_summary.csv and the figures
strategy_selection_curves / strategy_selection_votes (PNG + SVG).
"""
import sys, argparse
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
from sklearn.metrics import cohen_kappa_score
from sklearn.model_selection import train_test_split

# import the repo and validators modules, and the local scripts
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "validators"))
sys.path.insert(0, str(HERE))
from config import consts
from utils.path import parse_region_year_from_dir
from indices import map_labels_to_codes
from aggregate_molcopa_results import CLASS_TO_CODE, CODE_TO_CLASS, read_nodata_summary, threshold_display_name 
from plot_molcopa_accuracy import add_note, repel_labels, wilson_interval
from plot_molcopa_valid_ratio import (
    AXIS, CATEGORICAL, GRID, INK, INK_2, MUTED, RC, SURFACE, ordered_thresholds, region_name, save, style_axes,
)

# ------------------------------------------------------------------- constants ----
ANCHOR = 'N'                # always kept, upper end of the curve
BASE = 'Majority_3_0'       # largest coverage, lower end of the curve
COVERAGE_TOL = 0.001        # 0.1 pp: same map
MAIN_CLASS_SHARE = 0.05     # main classes: >= 5% of the Majority (0) mapped area
MIN_CLASS_SAMPLES = 20      # fewer reference samples -> UA flagged as uncertain
N_BOOTSTRAP = 1000
SEED = 42
TEST_SIZE = 0.3            # evaluate_molcopa_threshold.py defaults (--test-size, SEED)
LABEL_CODES = {k: v for k, v in consts.MOLCA_Label_Codes.items() if k != 'No data'}
KNEE_COLOR, FRONT_COLOR = CATEGORICAL[1], CATEGORICAL[0]


# ------------------------------------------------------------------- inputs ----

def find_cases(input_dirs, year):
    """Return a dictionary of {(region, val_set): {'report': Path, 'nodata': [records]}} for <Region>_<year>_UTM/Stats dirs."""
    cases, seen = {}, set()
    for scan in map(Path, input_dirs):
        for path in sorted(p for p in scan.rglob("*") if p.is_dir()):
            region, y = parse_region_year_from_dir(path.name)
            stats = path / "Stats"
            if not region or y != year or not stats.exists() or region in seen:
                continue
            seen.add(region)
            # overall summary. The nodata summary is the same for all validation sets of a region, so read it once
            nodata = read_nodata_summary(stats / "valid_data_stats" / "nodata_analysis_summary.csv", region, y)
            for report in sorted(p for p in stats.glob("evaluate_threshold_eval_report_*") if p.is_dir()):
                if (report / "threshold_metrics.csv").exists():
                    val_set = report.name.replace("evaluate_threshold_eval_report_", "")
                    cases[(region, val_set)] = {'report': report, 'nodata': nodata}
    return cases


def label_codes_of(values):
    """Reference labels (names or codes) -> legend codes; raises when they do not fit the legend."""
    numeric = pd.to_numeric(values, errors='coerce')
    if numeric.notna().all():
        if not set(numeric.astype(int)) <= set(LABEL_CODES.values()):
            raise ValueError("codes outside the legend")
        return numeric.astype(int).to_numpy()
    return map_labels_to_codes(values.astype(str), LABEL_CODES).to_numpy()


def split_metrics(truth, preds, thresholds):
    """
    For each threshold, compute the metrics of the predictions against the truth. Returns a DataFrame with one row per threshold and columns: overall_acc, Kappa, supports, Prec_<class>, Support_<class> for each class."""
    rows = {}
    for k, thr in enumerate(thresholds):
        has = ~np.isnan(preds[:, k])
        y, p = truth[has], preds[has, k].astype(int)
        row = {'overall_acc': float((y == p).mean()) if has.any() else np.nan,
               'Kappa': float(cohen_kappa_score(y, p)) if has.sum() > 1 else np.nan,
               'supports': int(has.sum())}
        for code, cls in CODE_TO_CLASS.items():
            sel = p == code
            row[f'Prec_{cls}'] = float((y[sel] == code).mean()) if sel.any() else np.nan
            row[f'Support_{cls}'] = int((y == code).sum())
            n = (y == code).sum() + sel.sum()
            row[f'F1_{cls}'] = float(2 * ((y == code) & sel).sum() / n) if n else np.nan
        rows[thr] = row
    return pd.DataFrame.from_dict(rows, orient='index')


def split_from_samples(report, test_rows, label_col=None):
    """
    No validation rows: reproduce evaluate_molcopa_threshold.py's default split on
    samples_full_with_pred.geojson. Returns (validation rows, test rows, (validation truth, validation
    predictions), label column), or None when the samples cannot be matched to threshold_metrics.csv.
    """
    path = report / "samples_full_with_pred.geojson"
    if not path.exists():
        print(f"  - {report.name}: no validation rows and no {path.name}")
        return None
    thresholds = ordered_thresholds(test_rows.index)  # same column order as the case table
    pts = gpd.read_file(path)
    pred_cols = [f"pred_thr_{thr}" for thr in thresholds]
    if not all(c in pts for c in pred_cols):
        print(f"  - {report.name}: {path.name} lacks some of {pred_cols}")
        return None
    preds = pts[pred_cols].apply(pd.to_numeric, errors='coerce').to_numpy(dtype=float)
    expected = test_rows.loc[thresholds, 'overall_acc'].to_numpy(dtype=float)

    # Find the label column: the label column is the one whose OA over all samples equals the 'test' rows (all samples)
    candidates = [label_col] if label_col else [c for c in pts.columns if c not in pred_cols and c != 'geometry']
    found = None
    for col in candidates:
        try:
            truth = label_codes_of(pts[col])
        except (ValueError, KeyError, TypeError):
            continue
        oa = split_metrics(truth, preds, thresholds)['overall_acc'].to_numpy()
        if np.nanmax(np.abs(oa - expected)) < 1e-6:
            found = col
            break
    if found is None:
        print(f"  - {report.name}: no column of {path.name} reproduces the OA of threshold_metrics.csv "
              f"(tried {candidates}); use --label_col")
        return None

    # Split the samples into validation and test sets, stratified by the reference labels. The validation set is used to compute metrics, and the test set is reported as-is.
    idx = np.arange(len(pts))
    try:
        val_idx, test_idx = train_test_split(idx, test_size=TEST_SIZE, stratify=pts[found], random_state=SEED)
    except ValueError as e:  # a class with a single sample cannot be stratified
        print(f"  - {report.name}: stratified split impossible ({e}); random split instead")
        val_idx, test_idx = train_test_split(idx, test_size=TEST_SIZE, random_state=SEED)
    # Compute the metrics for the validation and test sets using the split indices.
    val = split_metrics(truth[val_idx], preds[val_idx], thresholds)
    test = split_metrics(truth[test_idx], preds[test_idx], thresholds)
    print(f"  - {report.name}: label column '{found}', {len(val_idx)} validation / {len(test_idx)} test samples")
    return val, test, (truth[val_idx], preds[val_idx]), found


def case_table(region, val_set, report, nodata, label_col=None):
    """
    One row per strategy: raster coverage, validation and test metrics, class diagnostics; plus the
    validation (truth, predictions) when they come from the samples (else None).

    param region: the region name (without year and UTM)
    param val_set: the validation set name (from the report directory)
    param report: the path to the evaluate_threshold_eval_report_<val_set> directory
    param nodata: the nodata_analysis_summary.csv rows for this region
    param label_col: the label column to use for the evaluation
    """
    metrics = pd.read_csv(report / "threshold_metrics.csv")
    if 'set' not in metrics:
        raise ValueError(f"{report}: threshold_metrics.csv has no 'set' column (validation / test)")
    # get the validation and test rows, indexed by threshold.
    val = metrics[metrics['set'] == 'validation'].set_index('threshold')
    test = metrics[metrics['set'] == 'test'].set_index('threshold')
    samples, split_from = None, 'threshold_metrics'
    if val.empty: # no validation rows: reproduce the split from the samples
        if test.empty:
            raise ValueError(f"{report}: neither validation nor test rows in threshold_metrics.csv")
        made = split_from_samples(report, test, label_col)
        if made is None:
            raise ValueError(f"{report}: no validation rows and the split could not be reproduced from the samples")
        val, test, samples, _ = made # get the validation matrics, test metrics, and the validation samples (truth, predictions)
        split_from = f"samples_full_with_pred ({1 - TEST_SIZE:.0%} / {TEST_SIZE:.0%}, seed {SEED})"
    nd = {r['threshold']: r for r in nodata}

    # class shares of the mapped area and the main classes, from Majority (0)
    classes = list(CODE_TO_CLASS.values())
    shares = {thr: np.array([r.get(f'ratio_of_valid_{c}') or 0.0 for c in classes]) for thr, r in nd.items()}
    base_share = shares.get(BASE)
    main = [] if base_share is None else [c for c, s in zip(classes, base_share) if s >= MAIN_CLASS_SHARE]
    # macro-F1 classes: >= MIN_CLASS_SAMPLES validation samples under Majority (0)
    f1_classes = [c for c in classes if BASE in val.index and f'F1_{c}' in val.columns
                  and val.at[BASE, f'Support_{c}'] >= MIN_CLASS_SAMPLES]

    rows = []
    for thr in ordered_thresholds(val.index): # one row per strategy, in the order of THRESHOLD_ORDER
        v = val.loc[thr] # validation metrics
        n = int(v['supports']) # number of validation samples for this strategy
        lo, hi = wilson_interval(float(v['overall_acc']), n)
        coverage = nd[thr]['valid_ratio'] if thr in nd else np.nan # raster coverage of the mapped area
        ua = {c: (float(v.get(f'Prec_{c}', np.nan)), int(v.get(f'Support_{c}', 0))) for c in main} # user accuracy and sample count of the main classes
        defined = [c for c in ua if not np.isnan(ua[c][0])]  # NaN: MOLCOPA never maps the class here
        worst = min(defined, key=lambda c: ua[c][0]) if defined else None
        rows.append({
            'region': region, 'validation_set': val_set, 'source': 'threshold_metrics', 'split_from': split_from,
            'threshold': thr, 'threshold_label': threshold_display_name(thr),
            'coverage': coverage, 'coverage_from': 'raster' if thr in nd else 'missing',
            'val_oa': float(v['overall_acc']), 'val_oa_low': lo, 'val_oa_high': hi,
            'val_kappa': float(v['Kappa']), 'val_samples': n,
            'val_macro_f1': macro_f1_row(v, f1_classes),
            'test_macro_f1': macro_f1_row(test.loc[thr], f1_classes) if thr in test.index else np.nan,
            'f1_classes': ", ".join(f1_classes),
            'test_oa': float(test.loc[thr, 'overall_acc']) if thr in test.index else np.nan,
            'test_kappa': float(test.loc[thr, 'Kappa']) if thr in test.index else np.nan,
            'test_samples': int(test.loc[thr, 'supports']) if thr in test.index else 0,
            'class_tvd_to_base': (0.5 * np.abs(shares[thr] - base_share).sum()
                                  if base_share is not None and thr in shares else np.nan),
            'main_classes': ", ".join(main),
            'min_main_ua': ua[worst][0] if worst else np.nan,
            'min_main_ua_class': worst or "",
            'min_main_ua_samples': ua[worst][1] if worst else 0,
            'min_main_ua_uncertain': bool(worst and ua[worst][1] < MIN_CLASS_SAMPLES),
        })
    return pd.DataFrame(rows), samples


def macro_f1_row(row, classes):
    """Mean F1 over the classes that still have reference samples (Support_<c> > 0) in this row."""
    f1 = [row[f'F1_{c}'] for c in classes if row.get(f'Support_{c}', 0) > 0 and pd.notna(row[f'F1_{c}'])]
    return float(np.mean(f1)) if f1 else np.nan


def macro_f1_codes(y, p, codes):
    """macro_f1_row on arrays: y, p are the reference / predicted codes of the labelled samples."""
    f1 = []
    for code in codes:
        ref = (y == code).sum()
        if ref:
            f1.append(2 * ((y == code) & (p == code)).sum() / (ref + (p == code).sum()))
    return float(np.mean(f1)) if f1 else np.nan


def extra_tables(paths, year):
    """Cases from --extra_metrics tables (split unknown: their OA is used as the validation OA)."""
    if not paths:
        return []
    with plt.rc_context():  # the tools module changes rcParams on import
        sys.path.insert(0, str(REPO / "tools"))
        from plot_accuracy_vs_coverage import load_extra_metrics
    df = load_extra_metrics(paths)
    df = df[df['region'].str.contains(f"_{year}_UTM$")]
    tables = []
    for (region, val_set), g in df.groupby(['region', 'val_dataset']):
        g = g.set_index('threshold')
        rows = []
        for thr in ordered_thresholds(g.index):
            r = g.loc[thr]
            lo, hi = wilson_interval(r['overall_acc'], r['supports'])
            rows.append({
                'region': region.replace(f"_{year}_UTM", ""), 'validation_set': val_set, 'source': 'extra (split unknown)',
                'split_from': 'none',
                'threshold': thr, 'threshold_label': threshold_display_name(thr),
                'coverage': r['coverage'], 'coverage_from': 'extra table',
                'val_oa': r['overall_acc'], 'val_oa_low': lo, 'val_oa_high': hi,
                'val_kappa': r['Kappa'], 'val_samples': int(r['supports']),
                'val_macro_f1': np.nan, 'test_macro_f1': np.nan, 'f1_classes': "",
                'test_oa': np.nan, 'test_kappa': np.nan, 'test_samples': 0,
                'class_tvd_to_base': np.nan, 'main_classes': "", 'min_main_ua': np.nan,
                'min_main_ua_class': "", 'min_main_ua_samples': 0, 'min_main_ua_uncertain': False,
            })
        tables.append(pd.DataFrame(rows))
    return tables


# ------------------------------------------------------------------- method ----

def merge_duplicates(t):
    """duplicate_of: the strategy whose map this one repeats ('' for representatives)."""
    order = [ANCHOR] + [x for x in t['threshold'] if x != ANCHOR]
    t = t.set_index('threshold')
    dup = {}
    for i, a in enumerate(order):
        if a not in t.index or a in dup: # not in the table (e.g. no raster coverage) or already merged
            continue
        for b in order[i + 1:]:
            # the same map: same coverage (within COVERAGE_TOL), same validation OA and sample count
            if b in t.index and b not in dup and \
                    abs(t.at[a, 'coverage'] - t.at[b, 'coverage']) <= COVERAGE_TOL and \
                    t.at[a, 'val_samples'] == t.at[b, 'val_samples'] and \
                    abs(t.at[a, 'val_oa'] - t.at[b, 'val_oa']) < 1e-9:
                dup[b] = a
    return t.index.map(lambda x: dup.get(x, "")).tolist()


def dominates(coverage, accuracy, j, i):
    """True when strategy j dominates strategy i: at least as good on both criteria and better on one."""
    return (coverage[j] >= coverage[i] and accuracy[j] >= accuracy[i] and
            (coverage[j] > coverage[i] or accuracy[j] > accuracy[i]))


def pareto_front(coverage, accuracy, idx):
    """Indices (of idx) not dominated: no other has >= coverage and >= accuracy, one of them >."""
    result = []
    for i in idx: # for each strategy, check if it is dominated by any other strategy in idx
        if not (np.isfinite(coverage[i]) and np.isfinite(accuracy[i])) or coverage[i] < 0 or accuracy[i] < 0: 
            raise ValueError(f"Invalid coverage or accuracy for {i}: {coverage[i]}, {accuracy[i]}")
        for j in idx: # check if strategy j dominates strategy i
            if j != i and dominates(coverage, accuracy, j, i):
                break # if strategy j dominates strategy i, then strategy i is not on the Pareto front, so we break out of the inner loop
        else:
            result.append(i)
    return result # return the list of indices that are not dominated by any other strategy in idx


def dominated_by(coverage, accuracy, idx):
    """For every index of idx, the indices of idx that dominate it (empty list: on the Pareto front)."""
    return {i: [j for j in idx if j != i and dominates(coverage, accuracy, j, i)] for i in idx}


def knee(coverage, oa, candidates):
    """
    For the candidate strategies (dict thr -> index): dominated flags, signed distance above the line
    from N to Majority (0), and the knee (None when no strategy lies above the line).
    """
    # dominated: off the Pareto front. N and Majority (0) can be dominated too (N uses M=2, the Majority family
    # M=3; sample noise): analyse_case warns when they are.
    front = set(pareto_front(coverage, oa, list(candidates.values())))
    dominated = {thr: i not in front for thr, i in candidates.items()}
    x0, y0 = coverage[candidates[ANCHOR]], oa[candidates[ANCHOR]]
    x1, y1 = coverage[candidates[BASE]], oa[candidates[BASE]]
    norm = np.hypot(x1 - x0, y1 - y0)
    # signed distance above the line: positive when above, negative when below, NaN when the line is degenerate
    dist = {thr: ((x1 - x0) * (oa[i] - y0) - (y1 - y0) * (coverage[i] - x0)) / norm if norm > 0 else np.nan
            for thr, i in candidates.items()}
    # the knee is the non-dominated strategy farthest above the line (None when none is above)
    eligible = {thr: d for thr, d in dist.items()
                if thr not in (ANCHOR, BASE) and not dominated[thr] and d > 0}
    # the tie-breaker is the larger mean coverage (the OA is the same for all ties)
    return dominated, dist, (max(eligible, key=eligible.get) if eligible else None)


def analyse_case(t, metric='val_oa', suffix=''):
    """Steps 1-3 for one case with the accuracy column `metric`; result columns get `suffix`."""
    t = t.copy()
    t['duplicate_of'] = merge_duplicates(t)
    reps = t[t['duplicate_of'] == ""]
    if ANCHOR not in reps['threshold'].values or BASE not in reps['threshold'].values:
        raise ValueError(f"{t['region'].iat[0]} {t['validation_set'].iat[0]}: needs both {ANCHOR} and {BASE}")
    if reps[metric].isna().any():  # e.g. no macro-F1 for an external table
        t[f'dominated{suffix}'], t[f'distance_above_line{suffix}'], t[f'knee{suffix}'] = False, np.nan, False
        return t, None
    candidates = {thr: i for i, thr in zip(reps.index, reps['threshold'])}
    dominated, dist, best = knee(t['coverage'].to_numpy(), t[metric].to_numpy(), candidates)
    # dominated: True for strategies that are dominated by another (>= coverage and >= OA, one of them >)
    t[f'dominated{suffix}'] = [bool(dominated.get(thr, False)) for thr in t['threshold']]
    # distance_above_line: signed distance above the line from N to Majority (0) in the (coverage, OA) plane
    front = [thr for thr in candidates if not dominated[thr]]
    ends = (min(front, key=lambda thr: t.at[candidates[thr], 'coverage']),
            max(front, key=lambda thr: t.at[candidates[thr], 'coverage']))
    if ends != (ANCHOR, BASE):
        print(f"  ! {t['region'].iat[0]} {t['validation_set'].iat[0]} ({metric}): the ends of the non-dominated front "
              f"are {ends}, not ({ANCHOR}, {BASE}); the line still runs from {ANCHOR} to {BASE}")
    t[f'distance_above_line{suffix}'] = t['threshold'].map(dist)
    t[f'knee{suffix}'] = t['threshold'] == best
    return t, best


def vote(knees, coverage_mean):
    """Winner of a dict case -> knee strategy (None abstains); ties go to the larger mean coverage."""
    counts = pd.Series([k for k in knees.values() if k]).value_counts()
    if counts.empty:
        return None
    top = counts[counts == counts.max()].index
    return max(top, key=lambda thr: coverage_mean.get(thr, 0))


# ---------------------------------------------------------------- bootstrap ----

def validation_samples(report, thresholds, label_col=None):
    """
    Union of the validation samples written per strategy (val_with_pred_thr_<thr>.geojson):
    (reference codes, predictions: samples x strategies, NaN where the strategy has no label).
    """
    files = {thr: report / f"val_with_pred_thr_{thr}.geojson" for thr in thresholds}
    if not all(f.exists() for f in files.values()):
        return None
    frames = [gpd.read_file(f) for f in files.values()]
    pts = pd.concat(frames, ignore_index=True)
    pred_cols = [f"pred_thr_{thr}" for thr in thresholds]
    if label_col is None:
        others = [c for c in pts.columns if c not in pred_cols and c != 'geometry' and pts[c].dtype == object]
        ok = []
        for c in others:
            try:
                map_labels_to_codes(pts[c].dropna(), LABEL_CODES)
                ok.append(c)
            except (ValueError, KeyError):
                pass
        if len(ok) != 1:
            print(f"  - {report.name}: cannot identify the reference label column ({ok}); use --label_col")
            return None
        label_col = ok[0]
    pts = pts.assign(_key=pts.geometry.to_wkt() + "|" + pts[label_col].astype(str)).drop_duplicates('_key')
    truth = map_labels_to_codes(pts[label_col], LABEL_CODES).to_numpy()
    preds = pts[pred_cols].apply(pd.to_numeric, errors='coerce').to_numpy(dtype=float)
    return truth, preds


def resample_metric(t, samples, rng, metric='val_oa'):
    """
    One bootstrap replicate of the accuracy column `metric` of case table `t`: the validation samples
    (truth, predictions) are drawn with replacement and the metric recomputed per strategy. Without
    samples the point estimates are returned. Shared with select_molcopa_strategy_mcda.py.
    """
    values = t[metric].to_numpy().copy()
    if samples is None:
        return values
    truth, preds = samples  # preds: samples x strategies, NaN where the strategy has no label
    draw = rng.integers(0, len(truth), len(truth)) # draw with replacement
    y_all, p_all = truth[draw], preds[draw]
    codes = [CLASS_TO_CODE[c] for c in t['f1_classes'].iat[0].split(", ") if c]
    for i, thr in zip(t.index, t['threshold']):
        p = p_all[:, list(t['threshold']).index(thr)]
        has = ~np.isnan(p)
        y, p = y_all[has], p[has].astype(int)
        if not has.any():
            values[i] = np.nan
        elif metric == 'val_oa':
            values[i] = (y == p).mean()
        else:
            values[i] = macro_f1_codes(y, p, codes)
    return values


def bootstrap(tables, samples, n_boot, seed, metric='val_oa', suffix=''):
    """Share of replicates in which each strategy wins the vote; also per-case knee frequencies.
    To avoid bias, the validation samples are resampled and the knee is recomputed per case, then the votes are counted.
    """
    rng = np.random.default_rng(seed)
    wins, case_knees = {}, {key: {} for key in tables}
    coverage_mean = pd.concat(tables.values()).groupby('threshold')['coverage'].mean().to_dict()
    for _ in range(n_boot): # bootstrap replicates
        knees = {}
        for key, t in tables.items(): # per case
            reps = t[t['duplicate_of'] == ""] # representative strategies
            candidates = {thr: i for i, thr in zip(reps.index, reps['threshold'])} # thr -> index
            if np.isnan(t[metric].to_numpy()[list(candidates.values())]).any():  # no such metric for this case
                continue
            oa = resample_metric(t, samples.get(key), rng, metric)  # point estimates when no samples
            _, _, best = knee(t['coverage'].to_numpy(), oa, candidates)
            knees[key] = best
            case_knees[key][best] = case_knees[key].get(best, 0) + 1
        winner = vote(knees, coverage_mean)
        wins[winner] = wins.get(winner, 0) + 1
    return ({k: v / n_boot for k, v in wins.items()},
            {key: {k: v / n_boot for k, v in d.items()} for key, d in case_knees.items()})


# ------------------------------------------------------------------ figures ----

METRICS = {'': ('val_oa', "Validation OA (%)", "OA"), '_f1': ('val_macro_f1', "Validation macro-F1 (%)", "macro-F1")}


def plot_curves(cases, chosen, out_dir, suffix=''):
    col, ylabel, name = METRICS[suffix]
    cases = {k: t for k, t in cases.items() if t[col].notna().all()}
    keys = list(cases)
    ncols = min(4, len(keys))
    nrows = int(np.ceil(len(keys) / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(4.4 * ncols, 3.9 * nrows), layout="constrained",
                             squeeze=False, sharey=True)
    for ax, key in zip(axes.ravel(), keys):
        t = cases[key]
        reps = t[t['duplicate_of'] == ""]
        x0, y0 = t.loc[t['threshold'] == ANCHOR, ['coverage', col]].iloc[0]
        x1, y1 = t.loc[t['threshold'] == BASE, ['coverage', col]].iloc[0]
        ax.plot([x0 * 100, x1 * 100], [y0 * 100, y1 * 100], color=AXIS, linestyle='--', linewidth=1, zorder=1)
        front = reps[~reps[f'dominated{suffix}']].sort_values('coverage')
        ax.plot(front['coverage'] * 100, front[col] * 100, color=FRONT_COLOR, linewidth=1.5, zorder=2)
        if col == 'val_oa':
            ax.errorbar(front['coverage'] * 100, front[col] * 100,
                        yerr=[(front[col] - front['val_oa_low']) * 100, (front['val_oa_high'] - front[col]) * 100],
                        fmt='none', ecolor=FRONT_COLOR, alpha=0.35, linewidth=1, zorder=2)
        other = t[(t['duplicate_of'] != "") | t[f'dominated{suffix}']]
        ax.scatter(other['coverage'] * 100, other[col] * 100, s=26, facecolor=SURFACE, edgecolor=MUTED,
                   linewidth=1, zorder=3)
        ax.scatter(front['coverage'] * 100, front[col] * 100, s=34, color=FRONT_COLOR, edgecolor=SURFACE,
                   linewidth=1, zorder=4)
        k = t[t[f'knee{suffix}']]
        if k.empty:
            ax.text(0.98, 0.98, "no knee: no strategy above the line", transform=ax.transAxes, ha='right',
                    va='top', fontsize=7.5, color=MUTED)
        else:
            ax.scatter(k['coverage'] * 100, k[col] * 100, s=150, facecolor='none', edgecolor=KNEE_COLOR,
                       linewidth=2, zorder=5)
        labels = []
        for _, r in reps.iterrows():
            dups = t.loc[t['duplicate_of'] == r['threshold'], 'threshold_label'].tolist()
            text = " = ".join([r['threshold_label']] + dups)
            is_knee, is_dom = r[f'knee{suffix}'], r[f'dominated{suffix}']
            labels.append(ax.annotate(text, (r['coverage'] * 100, r[col] * 100), xytext=(6, 0),
                                      textcoords='offset points', fontsize=6.5, va='center',
                                      color=KNEE_COLOR if is_knee else (MUTED if is_dom else INK_2),
                                      fontweight='bold' if is_knee else 'normal'))
        repel_labels(ax, labels)
        flag = " *" if t['source'].iat[0] != 'threshold_metrics' else ""
        ax.set_title(f"{region_name(key[0])}, {key[1]}{flag}", loc='left', fontsize=10)
        ax.set_xlabel("Raster coverage (%)")
        ax.yaxis.grid(True, color=GRID, linewidth=0.8)
        ax.xaxis.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        style_axes(ax)
    for ax in axes[:, 0]:
        ax.set_ylabel(ylabel)
    for ax in axes.ravel()[len(keys):]:
        ax.set_visible(False)
    fig.suptitle(f"Pareto front per case, MOLCOPA {name} vs coverage; knee (cross-check) circled: "
                 f"{threshold_display_name(chosen) if chosen else 'none'}", x=0.01, ha='left', fontsize=12)
    note = ("Blue: non-dominated strategies" + (" with 95% Wilson intervals" if col == 'val_oa' else "") +
            "; hollow grey: dominated; 'A = B': strategies giving the same map. Dashed: line from N to Majority (0); "
            "the knee is the strategy farthest above it.")
    if col == 'val_oa':
        note += "\n* OA from an external table whose sample split is unknown."
    else:
        note += (f"\nMacro-F1: mean F1 over the case's classes with >= {MIN_CLASS_SAMPLES} validation samples under "
                 "Majority (0), each class weighted equally, while the class has reference samples.")
    add_note(fig, note)
    save(fig, out_dir, f"strategy_selection_curves{suffix}")


def plot_votes(summary, n_cases, n_abstain, out_dir, suffix=''):
    s = summary.sort_values(f'knee_wins{suffix}', ascending=True)
    y = np.arange(len(s))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 0.42 * len(s) + 1.8), layout="constrained", sharey=True)
    colors = [KNEE_COLOR if c else FRONT_COLOR for c in s[f'chosen{suffix}']]
    ax1.barh(y, s[f'knee_wins{suffix}'], color=colors, height=0.6)
    for yi, v in zip(y, s[f'knee_wins{suffix}']):
        ax1.text(v + 0.05, yi, f"{v:d}", va='center', fontsize=8, color=INK_2)
    ax1.set_yticks(y, [f"{lab} (always kept)" if thr == ANCHOR else lab
                       for thr, lab in zip(s['threshold'], s['threshold_label'])])
    ax1.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True))
    ax1.set_title("Knee in how many cases", loc='left', fontsize=11)
    ax1.set_xlabel("Cases")
    ax2.barh(y, s[f'bootstrap_share{suffix}'] * 100, color=colors, height=0.6)
    for yi, v in zip(y, s[f'bootstrap_share{suffix}']):
        if pd.notna(v):
            ax2.text(v * 100 + 1, yi, f"{v:.0%}", va='center', fontsize=8, color=INK_2)
    ax2.set_xlim(0, 105)
    ax2.set_title("Chosen in bootstrap replicates", loc='left', fontsize=11)
    ax2.set_xlabel("Replicates (%)")
    for ax in (ax1, ax2):
        ax.xaxis.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        style_axes(ax)
    fig.suptitle(f"Which strategy complements N (knee on {METRICS[suffix][2]})", x=0.01, ha='left', fontsize=12)
    add_note(fig, f"Orange: chosen strategy. {n_cases} cases, {n_abstain} without a knee. N and Majority (0) are "
                  f"the ends of the curve and cannot be the knee. Bootstrap: validation samples resampled; cases "
                  f"without sample files keep their knee.")
    save(fig, out_dir, f"strategy_selection_votes{suffix}")


# --------------------------------------------------------------------- main ----

def main():
    parser = argparse.ArgumentParser(description="Choose the MOLCOPA strategy that complements N (see module doc).")
    parser.add_argument("--input_dirs", nargs="+", required=True, help="Same as aggregate_molcopa_results.py.")
    parser.add_argument("--out_dir", required=True, type=Path)
    parser.add_argument("--year", type=int, default=2019, help="Year with point evaluation (default 2019).")
    parser.add_argument("--extra_metrics", nargs="*", default=[], help="Tables for tools/plot_accuracy_vs_coverage.py.")
    parser.add_argument("--label_col", default=None, help="Reference label column of the sample GeoJSONs (auto).")
    parser.add_argument("--n_bootstrap", type=int, default=N_BOOTSTRAP)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    found = find_cases(args.input_dirs, args.year) # region, validation_set -> {'report': path, 'nodata': nodata rows}
    tables, from_samples = {}, {}
    for key, c in found.items():
        tables[key], correct = case_table(key[0], key[1], c['report'], c['nodata'], args.label_col)
        if correct is not None:
            from_samples[key] = correct
    for t in extra_tables(args.extra_metrics, args.year):
        tables[(t['region'].iat[0], t['validation_set'].iat[0])] = t
    if not tables:
        raise SystemExit("No cases found.")
    for key, t in tables.items():
        if t['coverage'].isna().any():
            raise ValueError(f"{key}: no raster coverage for {t.loc[t['coverage'].isna(), 'threshold'].tolist()}")

    knees = {'': {}, '_f1': {}}
    for key in list(tables):
        for suffix, (col, _, _) in METRICS.items():
            tables[key], knees[suffix][key] = analyse_case(tables[key], col, suffix)
        print(f"{key}: knee on OA = {knees[''][key]}, on macro-F1 = {knees['_f1'][key]}")
    all_rows = pd.concat(tables.values(), ignore_index=True)
    coverage_mean = all_rows.groupby('threshold')['coverage'].mean().to_dict()
    chosen = {suffix: vote(k, coverage_mean) for suffix, k in knees.items()}

    # bootstrap from the per-sample files, checked against threshold_metrics.csv
    samples = dict(from_samples)  # already checked against threshold_metrics.csv
    for key, c in found.items():
        if key in samples:
            continue
        made = validation_samples(c['report'], list(tables[key]['threshold']), args.label_col)
        if made is None:
            continue
        truth, preds = made
        oa = np.array([(truth[~np.isnan(p)] == p[~np.isnan(p)]).mean() for p in preds.T])
        diff = np.nanmax(np.abs(oa - tables[key]['val_oa'].to_numpy()))
        if diff > 1e-6:
            print(f"  - {key}: sample files give OA differing by {diff:.3g} from threshold_metrics.csv; not bootstrapped")
            continue
        samples[key] = made
    print(f"Bootstrap on {len(samples)} of {len(tables)} cases ({args.n_bootstrap} replicates)")
    share = {}
    for suffix, (col, _, _) in METRICS.items():
        share[suffix], case_share = (bootstrap(tables, samples, args.n_bootstrap, SEED, col, suffix)
                                     if samples else ({}, {}))
        all_rows[f'knee_bootstrap_share{suffix}'] = [
            case_share.get((r, v), {}).get(thr, 0.0) if (r, v) in samples else np.nan
            for r, v, thr in zip(all_rows['region'], all_rows['validation_set'], all_rows['threshold'])]
    all_rows.to_csv(args.out_dir / "strategy_selection_cases.csv", index=False)

    summary = all_rows.groupby('threshold').agg(threshold_label=('threshold_label', 'first'),
                                                mean_coverage=('coverage', 'mean'), mean_val_oa=('val_oa', 'mean'),
                                                mean_test_oa=('test_oa', 'mean'),
                                                mean_val_macro_f1=('val_macro_f1', 'mean'),
                                                mean_test_macro_f1=('test_macro_f1', 'mean'),
                                                mean_class_tvd_to_base=('class_tvd_to_base', 'mean'))
    summary = summary.reindex(ordered_thresholds(summary.index))
    summary['always_kept'] = summary.index == ANCHOR
    wins = {}
    for suffix in METRICS:
        wins[suffix] = pd.Series([k for k in knees[suffix].values() if k]).value_counts()
        internal = pd.Series([k for key, k in knees[suffix].items() if k and key in found]).value_counts()
        summary[f'knee_wins{suffix}'] = wins[suffix].reindex(summary.index).fillna(0).astype(int)
        summary[f'knee_wins_internal_cases{suffix}'] = internal.reindex(summary.index).fillna(0).astype(int)
        summary[f'bootstrap_share{suffix}'] = (pd.Series(share[suffix]).reindex(summary.index).fillna(0.0)
                                               if share[suffix] else np.nan)
        summary[f'chosen{suffix}'] = summary.index == chosen[suffix]
    summary.reset_index().to_csv(args.out_dir / "strategy_selection_summary.csv", index=False)
    print(f"-> Saved: {args.out_dir / 'strategy_selection_cases.csv'} and strategy_selection_summary.csv")

    with plt.rc_context(RC):
        for suffix in METRICS:
            k = {key: v for key, v in knees[suffix].items() if tables[key][METRICS[suffix][0]].notna().all()}
            plot_curves(tables, chosen[suffix], args.out_dir, suffix)
            plot_votes(summary.reset_index().rename(columns={'index': 'threshold'}), len(k),
                       sum(v is None for v in k.values()), args.out_dir, suffix)

    for suffix, (_, _, name) in METRICS.items():
        c = chosen[suffix]
        n = sum(tables[key][METRICS[suffix][0]].notna().all() for key in tables)
        print(f"Knee on {name}: N (always kept) + M* = {c} ({threshold_display_name(c) if c else '-'}); "
              f"knee in {wins[suffix].get(c, 0)} of {n} cases"
              + (f", chosen in {share[suffix].get(c, 0):.0%} of bootstrap replicates" if share[suffix] else ""))


if __name__ == "__main__":
    main()
