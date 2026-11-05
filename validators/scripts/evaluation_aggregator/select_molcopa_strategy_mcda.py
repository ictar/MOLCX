#!/usr/bin/env python
"""
Choose the MOLCOPA strategy that complements N as reference for benchmarking CCI HRLC: Pareto front +
multi-criteria decision analysis (MCDA) on the two criteria raster coverage and accuracy, following the
standard MCDA steps (Belton & Stewart 2002; Malczewski & Rinner 2015). Only MOLCOPA's own quality is used, never the
agreement with CCI (that would be circular). N is always kept, so it cannot be chosen: the candidates to
complement it are the strategies on the Pareto front with more coverage than N (see case_utilities).

Inputs exactly as select_molcopa_strategy.py (validation split, samples checked against
threshold_metrics.csv). Every step writes a numbered CSV and a figure (PNG + SVG) in <out_dir>/mcda/;
accuracy-dependent steps run for OA (no suffix) and macro-F1 ('_f1'). A case is one region x
validation set.

  1. Decision matrix: alternatives (strategies) x criteria (coverage, OA, macro-F1) per case; strategies
     giving the same map are merged.                                          01_decision_matrix
  2. Pareto screening: the non-dominated strategies and, for the others, who dominates them
     (Miettinen 1999).                                                        02_pareto
  3. Normalisation: min-max over each case's front, 0 = worst and 1 = best on the front
     (Jahan & Edwards 2015).                                                  03_normalised
  4. Weighting: the weight w on coverage is swept over [0, 1] (accuracy 1 - w), so no weight has to
     be chosen.                                                               04_weights (CSV only)
  5. Aggregation: SAW utility w * coverage_n + (1 - w) * accuracy_n (Triantaphyllou 2000; Marler &
     Arora 2010; only the convex part of the front can win, Das & Dennis 1997) and TOPSIS (Hwang & Yoon
     1981) for every w and case; the winner is the candidate with the highest utility.
                                                                              05_utilities, 05_utilities_topsis, 05_iso_utility
  6. Ranking: ranks at equal weights (w = 0.5), per case and for all regions (every region weighted
     equally, its weight shared by its validation sets).                     06_ranking
  7. Sensitivity: weight stability intervals of the winner (Mareschal 1988; Triantaphyllou & Sanchez
     1997) and rank acceptability, the share of w at each rank (SMAA, Lahdelma et al. 1998).
                                                                              07_weight_intervals, 07_rank_acceptability, 07_sensitivity
  8. Across regions and robustness: global utility per w, leave-one-region-out (Roberts et al. 2017)
     and a bootstrap of the validation samples (Efron & Tibshirani 1993), with 95 % percentile confidence
     intervals of the validation accuracy.                                   08_global_utility, 08_bootstrap,
                                                                              08_accuracy_ci, 08_robustness
  9. Recommendation: the winner under each decision rule, side by side: equal weights (primary), widest
     weight range, widest weight range except the two ends, most often in the top 3.    09_rules

The weight w is the price of coverage relative to accuracy (maximising accuracy + g * coverage).
"""
import argparse
import sys
import textwrap
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from select_molcopa_strategy import (  
    ANCHOR, COVERAGE_TOL, METRICS, N_BOOTSTRAP, SEED, case_table, dominated_by, find_cases, pareto_front,
    resample_metric,
)
from aggregate_molcopa_results import threshold_display_name  
from plot_molcopa_accuracy import add_note, heat_cmap, repel_labels  
from plot_molcopa_valid_ratio import (  
    AXIS, CATEGORICAL, GRID, INK_2, MUTED, RC, SURFACE, cell_text, draw_heatmap, ordered_thresholds,
    region_name, save, style_axes, text_color_on,
)

WEIGHTS = np.round(np.linspace(0, 1, 101), 2)       # grid for weight on coverage
BOOT_WEIGHTS = np.round(np.linspace(0, 1, 21), 2)   # coarser grid for the bootstrap
EQUAL = 0.5
# step 5 iso-utility figure: line style and colour per weight on coverage (equal weights darker)
ISO_LINES = {0.25: (':', MUTED), 0.5: ('--', INK_2), 0.75: ('-.', MUTED)}
ALL = "All regions (equal weight)"


# ------------------------------------------------------------------- method ----

def normalised(values, front):
    """Min-max normalisation over the front: 0 = worst, 1 = best on the front (1 when all are equal)."""
    low, high = values[front].min(), values[front].max() # get the minimum and maximum values of the front strategies
    return (values - low) / (high - low) if high > low else np.ones_like(values) # so the best on the front is 1, the worst is 0, and if all are equal, return an array of ones


# SAW and TOPSIS methods can be found in https://link.springer.com/article/10.1007/s10479-023-05339-w
def saw(cov_normalised, acc_normalised, w):
    """Simple additive weighting: weighted sum of the normalised criteria."""
    return w * cov_normalised + (1 - w) * acc_normalised


def topsis(cov_normalised, acc_normalised, w):
    """Technique for Order of Preference by Similarity to Ideal Solution (TOPSIS):
    Relative closeness to the ideal (1, 1) of the normalised front, weighted Euclidean distances."""
    d_plus = np.sqrt((w * (1 - cov_normalised)) ** 2 + ((1 - w) * (1 - acc_normalised)) ** 2)
    d_minus = np.sqrt((w * cov_normalised) ** 2 + ((1 - w) * acc_normalised) ** 2)
    total = d_plus + d_minus
    return np.where(total > 0, d_minus / np.where(total > 0, total, 1), 0.0)


METHODS = {'SAW': saw, 'TOPSIS': topsis}


def case_utilities(t, metric, method, weights, values=None):
    """
    One case: Pareto front (as step 2), min-max normalisation over it (as step 3) and the utility of every
    strategy at every weight (step 5). Returns
      - util: utilities, strategies x weights; a merged strategy gets the utility of the map it repeats;
      - winnable: True for the candidates to complement N (merged strategies follow their representative):
        on the front, not N (nor the same map as N) and with more coverage than N, since N is always kept and
        the complement is there to add coverage. N still takes part in the front and the normalisation.
        Every strategy has a utility, but only winnable ones can win: winners() leaves the others out;
      - the front (strategy names).
    Front and normalisation are recomputed here rather than taken from steps 2-3 because the bootstrap calls
    this function with resampled accuracies (`values`), which change the front and the normalisation.
    """
    acc = t[metric].to_numpy(dtype=float) if values is None else values
    cov = t['coverage'].to_numpy(dtype=float)
    reps = [i for i in t.index if t.at[i, 'duplicate_of'] == ""]
    front = pareto_front(cov, acc, reps) # Pareto front
    cov_n, acc_n = normalised(cov, front), normalised(acc, front) # min-max normalisation over the front
    util = np.array([METHODS[method](cov_n, acc_n, w) for w in weights]).T  # SAW / TOPSIS for every strategy at every w
    out = pd.DataFrame(util, index=t['threshold'], columns=weights)
    on_front = set(t.loc[front, 'threshold'])
    rep_of = {thr: (dup or thr) for thr, dup in zip(t['threshold'], t['duplicate_of'])}
    out = out.loc[[rep_of[thr] for thr in out.index]].set_axis(out.index)  # duplicates = their map
    # candidates to complement N: on the front, not N (nor its map) and more coverage than N
    cov_of = dict(zip(t['threshold'], cov))
    candidates = {thr for thr in on_front if thr != ANCHOR and cov_of[thr] > cov_of[ANCHOR]} # candidates = on the front ∧ not N ∧ coverage > coverage of N
    if not candidates:
        raise ValueError(f"{t['region'].iat[0]} {t['validation_set'].iat[0]}: no front strategy has more coverage "
                         "than N, so nothing can complement it")
    winnable = pd.Series([rep_of[thr] in candidates for thr in out.index], index=out.index) # winnable = whether a strategy (or its representative) is a candidate
    return out, winnable, sorted(on_front)


def region_weights(keys):
    """Every region the same total weight, shared equally by its validation sets."""
    regions = pd.Series([k[0] for k in keys])
    counts = regions.value_counts()
    return {k: 1 / len(counts) / counts[k[0]] for k in keys}


def winners(util, winnable, order):
    """Winner per weight: highest utility among winnable strategies; ties go to the earlier one in `order`."""
    u = util.where(winnable, -np.inf, axis=0).reindex(order) # set the utility of non-winnable strategies to -inf and reindex according to the specified order (N, Majority, then the rest)
    return u.idxmax(axis=0) # return the index (strategy) of the maximum utility for each weight


def global_utilities(case_utils, keys):
    rw = region_weights(keys)
    total = sum(case_utils[k][0] * rw[k] for k in keys) # weighted sum of utilities across cases, weighted by region weights
    winnable = pd.concat([case_utils[k][1] for k in keys], axis=1).any(axis=1)
    return total, winnable


def weight_intervals(win):
    """Per strategy: share of weights won, first and last weight, number of separate intervals."""
    rows = {}
    runs = (win != win.shift()).cumsum() # identify contiguous runs of the same winner by creating a cumulative sum of the boolean series where the winner changes
    for thr, g in win.groupby(win): # group the weights by the winning strategy
        rows[thr] = {
            'win_share': len(g) / len(win), # share of weights won by the strategy
            'w_from': g.index.min(), 'w_to': g.index.max(), # first and last weight where the strategy is the winner
            'n_intervals': runs[g.index].nunique() # number of separate intervals where the strategy is the winner
        }
    return pd.DataFrame.from_dict(rows, orient='index')


def widest(win, exclude=(), w_max=1.0, coverage_mean=None):
    """Strategy (not in `exclude`) winning over the widest share of the weights <= w_max; ties: more coverage."""
    share = win[(win.index <= w_max + 1e-9) & ~win.isin(exclude)].value_counts()
    if share.empty:
        return None, np.nan
    top = share[share == share.max()].index
    best = max(top, key=lambda thr: (coverage_mean or {}).get(thr, 0))
    return best, share[best] / (win.index <= w_max + 1e-9).sum()


def stability_interval(win, w=EQUAL):
    """Contiguous range of weights around w over which the winner at w stays the winner."""
    weights, champ = list(win.index), win[w]
    i = weights.index(w)
    lo = hi = i
    while lo > 0 and win.iat[lo - 1] == champ:
        lo -= 1
    while hi < len(weights) - 1 and win.iat[hi + 1] == champ:
        hi += 1
    return champ, weights[lo], weights[hi]


PRIMARY = 'Equal weights (w = 0.5)'  # the main rule; the others are shown next to it


def decision_rules(util, winnable, win, order, coverage_mean):
    """Winner and detail of every decision rule for one weight sweep (utilities and winner per weight).
    N cannot win any rule (it is always kept; the winners are the candidates to complement it, see case_utilities).
    """
    # [Rule 1] equal weights (primary rule): the winner at w = 0.5, with its stability interval
    champ, lo, hi = stability_interval(win)
    out = {PRIMARY: (champ, f"w {lo:.2f}-{hi:.2f}")}
    # [Rule 2] widest weight range: the strategy winning over the widest share of the weights, with that share
    thr, share = widest(win, coverage_mean=coverage_mean)
    out['Widest weight range'] = (thr, f"{share:.0%} of w") #  SMAA rank-1
    # [Rule 3] widest weight range except the two ends:
    #  the ends of the front win the extreme weights by construction (w = 0: most accurate candidate, w = 1: most
    # coverage), so they also win wide ranges; without them, the widest range shows the most stable compromise
    thr, share = widest(win, exclude=(win.iat[0], win.iat[-1]), coverage_mean=coverage_mean)
    out['Widest weight range, except the two ends'] = (thr, f"{share:.0%} of w" if thr else "no compromise")
    # [Rule 4] most often in the top 3: the strategy that is most often among the top 3 at every weight, with its share
    top3 = rank_acceptability(util, winnable, order)[[1, 2, 3]].sum(axis=1)
    best = max(top3[top3 == top3.max()].index, key=lambda t: coverage_mean.get(t, 0))
    out['Most often in the top 3'] = (best, f"{top3[best]:.0%} of w") # SMAA
    return out


# ---------------------------------------------------------------- bootstrap ----

CI = (2.5, 97.5)   # percentile bootstrap, 95 % confidence intervals


def bootstrap_mcda(tables, samples, keys, metric, n_boot, order):
    """
    Bootstrap of the validation samples (global SAW, coarse weight grid BOOT_WEIGHTS). In every replicate the
    validation points of each case are drawn at random with replacement (n of n, the same draw for all strategies,
    seed SEED); accuracy, front, normalisation, candidates and utilities are recomputed, coverage is fixed. Returns
      - share: strategies x weights, the share of replicates in which each strategy is the global winner;
      - accuracy: per case, the resampled accuracies (replicates x rows of the case table), for the confidence
        intervals of step 8.
    """
    rng = np.random.default_rng(SEED)
    tally = pd.DataFrame(0, index=order, columns=BOOT_WEIGHTS, dtype=float)
    accuracy = {k: [] for k in keys}
    for _ in range(n_boot):
        # for each case, resample and recompute the accuracies, then the utilities and candidates with them
        values = {k: resample_metric(tables[k], samples.get(k), rng, metric) for k in keys}
        case_utils = {k: case_utilities(tables[k], metric, 'SAW', BOOT_WEIGHTS, values[k]) for k in keys}
        total, winnable = global_utilities(case_utils, keys) # aggregate the utilities and winnable strategies across all cases
        for w, thr in winners(total, winnable, order).items():
            tally.at[thr, w] += 1 # increment the count for the winning strategy at each weight
        for k in keys:
            accuracy[k].append(values[k])
    return tally / n_boot, {k: np.vstack(v) for k, v in accuracy.items()}


def accuracy_ci(boot_accuracy, tables, samples, keys, metric):
    """Validation accuracy of every strategy in every case with its 95 % percentile bootstrap interval."""
    rows = []
    for k in keys:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', RuntimeWarning)   # a strategy without any label: all NaN
            lo, hi = np.nanpercentile(boot_accuracy[k], CI, axis=0)   # columns = rows of the case table
        for i, (_, r) in enumerate(tables[k].iterrows()):
            rows.append({'case': case_name(k), 'region': k[0], 'validation_set': k[1], 'threshold': r['threshold'],
                         'duplicate_of': r['duplicate_of'], 'n_validation': len(samples[k][0]),
                         'estimate': r[metric], 'ci_low': lo[i], 'ci_high': hi[i]})
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ helpers ----

# fixed colours, so that the strategies that win next to each other are easy to tell apart: MixOAMajor (0.67) blue,
# Majority (0) orange, Majority (0.8) green; N, always kept and never a winner, neutral dark grey
STRATEGY_COLORS = {
    'MixOAMajor_3_067': CATEGORICAL[0], 'Majority_3_0': CATEGORICAL[1], 'Majority_3_08': CATEGORICAL[5],
    'Majority_3_05': CATEGORICAL[6], 'Majority_3_067': CATEGORICAL[3], 'Majority_3_07': CATEGORICAL[4],
    'Majority_3_09': CATEGORICAL[2], 'N-1': CATEGORICAL[7], ANCHOR: INK_2,
}


def case_name(key):
    return f"{region_name(key[0])}, {key[1]}"


def strategy_colors(order):
    """One fixed colour per strategy, the same in every figure; a strategy not in STRATEGY_COLORS gets grey."""
    return {thr: STRATEGY_COLORS.get(thr, MUTED) for thr in order}


def rep_label(t, thr):
    """'A = B = C' when other strategies give the same map as thr in case table t."""
    dups = t.loc[t['duplicate_of'] == thr, 'threshold'].tolist()
    return " = ".join(threshold_display_name(x) for x in [thr] + dups)


def case_grid(n, sharey=False):
    ncols = min(4, n)
    nrows = int(np.ceil(n / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(4.4 * ncols, 3.9 * nrows), layout="constrained",
                             squeeze=False, sharey=sharey)
    for ax in axes.ravel()[n:]:
        ax.set_visible(False)
    return fig, axes.ravel()[:n]


def style_panel(ax):
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axes(ax)


def strategy_legend(fig, colors, used, title="Strategy"):
    handles = [plt.Rectangle((0, 0), 1, 1, color=colors[t]) for t in used]
    fig.legend(handles, [threshold_display_name(t) for t in used], loc='outside right upper', frameon=False,
               fontsize=9, title=title, title_fontsize=9)


def write_step(out_dir, name, df, fig=None):
    """Every step: its table as CSV and, when it has one, its figure (PNG + SVG), both named after the step."""
    df.to_csv(out_dir / f"{name}.csv", index=False)
    print(f"-> Saved: {out_dir / name}.csv")
    if fig is not None:
        save(fig, out_dir, name)


def rank_acceptability(util, winnable, order):
    """Share of the weights at which each winnable strategy has rank 1, 2, ... (equal utilities share a rank, as in step 6).
    """
    u = util.loc[[t for t in order if t in util.index and winnable[t]]] # only winnable strategies, in the specified order
    ranks = u.rank(method='min', ascending=False)  # per weight (column)
    return pd.DataFrame({
                r: (ranks == r).sum(axis=1) for r in range(1, len(u) + 1) # count how many weights each strategy has rank r
            }) / len(u.columns)


def sweep(case_utils, keys, regions, order):
    """Winners per weight for every scope: each case, all regions and each leave-one-region-out run."""
    scopes = {case_name(k): [k] for k in keys} # each case, total=7
    scopes[ALL] = keys # all regions together, total=1
    scopes.update({f"Without {region_name(r)}": [k for k in keys if k[0] != r] for r in regions}) # leave-one-region-out, total=4
    out = {}
    for scope, ks in scopes.items():
        if len(ks) == 1: # only one case, so no need to aggregate over regions
            util, winnable = case_utils[ks[0]][0], case_utils[ks[0]][1]
        else:
            util, winnable = global_utilities(case_utils, ks)
        out[scope] = (util, winnable, winners(util, winnable, order))
    return out


# -------------------------------------------------------------------- steps ----

def step1_decision_matrix(tables, keys, out_dir):
    """1. Alternatives x criteria per case; duplicates (same map) are marked.

    Corresponds to the step 2-4 in Dodgson et al. (2009) (Figure 5.1)
    """
    rows = []
    for k in keys: # k is (region, validation_set)
        for _, r in tables[k].iterrows():
            rows.append({'case': case_name(k), 'region': k[0], 'validation_set': k[1], 'threshold': r['threshold'],
                         'threshold_label': r['threshold_label'], 'coverage': r['coverage'], 'val_oa': r['val_oa'],
                         'val_macro_f1': r['val_macro_f1'], 'val_samples': r['val_samples'],
                         'duplicate_of': r['duplicate_of']})
    df = pd.DataFrame(rows) # each row is one strategy in one case, with its criteria and whether it is a duplicate of another strategy

    order = ordered_thresholds(df['threshold'].unique())
    cases = [case_name(k) for k in keys]
    criteria = [('coverage', "Raster coverage (%)"), ('val_oa', "Validation OA (%)"),
                ('val_macro_f1', "Validation macro-F1 (%)")] # three criteria to evaluate the strategies
    # now we can plot
    fig, axes = plt.subplots(
        1, 3, figsize=(3 * (1.0 * len(cases) + 1.2) + 2, 0.42 * len(order) + 2.6),
        layout="constrained", sharey=True)
    for i, (ax, (col, title)) in enumerate(zip(axes, criteria)):
        table = df.pivot(index='threshold', columns='case', values=col).reindex(index=order, columns=cases)
        merged_into = df.pivot(index='threshold', columns='case', values='duplicate_of').reindex(
            index=order, columns=cases).to_numpy()
        muted = merged_into != ""
        table.index = [threshold_display_name(t) for t in table.index]
        # colour from this criterion's minimum (lightest) to its maximum (darkest), so that differences show;
        # the cells keep the original values in %
        low, high = np.nanmin(table.to_numpy()), np.nanmax(table.to_numpy())
        scaled = (table - low) / (high - low) if high > low else table * 0 + 1
        # merged cells (same map as another strategy) also name the strategy they are merged into
        texts = [["–" if np.isnan(v) else cell_text(v, "{:.1f}")
                  + (f"\n= {threshold_display_name(into).replace('Majority', 'Maj')}" if into else "")
                  for v, into in zip(row, into_row)] for row, into_row in zip(table.to_numpy(), merged_into)]
        draw_heatmap(ax, scaled, {c: c for c in cases}, heat_cmap(), i == 0, True, vmax=1.0, fontsize=7.5,
                     muted=muted, texts=texts)
        ax.set_title(f"{title}, colour range: {low * 100:.0f}–{high * 100:.0f}", loc='left', fontsize=11)
    fig.suptitle(f"Step 1 · Decision matrix: {len(order)} strategies (alternatives) x {len(criteria)} criteria, per case ({len(cases)} cases)", x=0.01, ha='left',
                 fontsize=12)
    add_note(fig, "Validation split. Each panel is coloured from its own minimum (lightest) to its maximum (darkest); "
                  "the numbers are the values in %. Grey cells '= X': the strategy gives the same map as X (same "
                  "coverage within 0.1 pp and identical predictions on every validation sample) and is merged into X.")
    write_step(out_dir, "01_decision_matrix", df, fig)
    return df


def pareto_rows(t, k, metric):
    """Step 2 for one case: on_front, position on the front and dominators of every strategy (merged ones inherit)."""
    cov, acc = t['coverage'].to_numpy(dtype=float), t[metric].to_numpy(dtype=float) # two criteria: coverage and accuracy. accuracy is either OA or macro-F1 depending on the metric argument
    reps = [i for i in t.index if t.at[i, 'duplicate_of'] == ""] # indices of strategies that are not duplicates
    front = pareto_front(cov, acc, reps) # indices of strategies that are on the Pareto front (not dominated by any other strategy)
    dom = dominated_by(cov, acc, reps) # dictionary: for each strategy index, the list of indices that dominate it
    position = {i: p for p, i in enumerate(sorted(front, key=lambda i: cov[i]), start=1)}
    index_of = {thr: i for i, thr in zip(t.index, t['threshold'])}
    rows = []
    for i in t.index: # for each strategy index in the case table
        dup = t.at[i, 'duplicate_of']
        r = index_of[dup] if dup else i  # a merged strategy is the same map as its representative: same results
        rows.append({
            'case': case_name(k), 'threshold': t.at[i, 'threshold'],
            'coverage': cov[i], 'accuracy': acc[i], # criteria values
            'duplicate_of': dup, # if dup is not empty, this strategy is a duplicate of another strategy
            'on_front': r in position, # whether the strategy (or the map it repeats) is on the Pareto front
            'front_position_by_coverage': position.get(r, np.nan), # position on the front, sorted by coverage
            'dominated_by': ", ".join(t.at[j, 'threshold'] for j in dom.get(r, [])) # the strategies that dominate it (empty if on the front)
        })
    return rows, (cov, acc, reps, front, dom, position)


def draw_pareto_panel(ax, t, k, name, colors, screening, fontsize=6.5, point=1.0):
    """One case of step 2: the front joined and filled, dominated strategies hollow with a dotted line to the
    nearest strategy dominating them. `point` scales the markers (larger in the single-case figures)."""
    cov, acc, reps, front, dom, position = screening
    f_sorted = sorted(front, key=lambda i: cov[i])
    ax.plot(cov[f_sorted] * 100, acc[f_sorted] * 100, color=INK_2, linewidth=1.2 * point, zorder=2) # the Pareto front line
    labels = []
    for i in reps: # for each strategy index that is not a duplicate
        thr = t.at[i, 'threshold']
        if i in position: # if the strategy is on the Pareto front
            ax.scatter(cov[i] * 100, acc[i] * 100, s=46 * point ** 2, color=colors[thr], edgecolor=SURFACE,
                       linewidth=1, zorder=4) # plot the strategy as a filled circle
        else:
            j = min(dom[i], key=lambda j: np.hypot(cov[j] - cov[i], acc[j] - acc[i])) # find the nearest strategy that dominates this strategy
            ax.plot([cov[i] * 100, cov[j] * 100], [acc[i] * 100, acc[j] * 100], color=MUTED, linestyle=':',
                    linewidth=1, zorder=1) # plot a dotted line from the dominated strategy to the nearest dominating strategy
            ax.scatter(cov[i] * 100, acc[i] * 100, s=34 * point ** 2, facecolor=SURFACE, edgecolor=MUTED,
                       linewidth=1, zorder=3) # plot the dominated strategy as a hollow circle
        labels.append(ax.annotate(rep_label(t, thr), (cov[i] * 100, acc[i] * 100), xytext=(6 * point, 0),
                                  textcoords='offset points', fontsize=fontsize, va='center',
                                  color=INK_2 if i in position else MUTED, zorder=5,
                                  bbox=dict(facecolor=SURFACE, edgecolor='none', pad=0.6, alpha=0.85)))  # lines do not cross the text
    repel_labels(ax, labels)
    ax.set_xlabel("Raster coverage (%)")
    ax.set_ylabel(f"Validation {name} (%)")
    style_panel(ax)


def step2_pareto(tables, keys, metric, name, suffix, colors, out_dir):
    """2. Dominance screening: on_front, and who dominates the others. Writes one figure with a panel per case and
    one with all fronts on a single plot (02_pareto_overlay<suffix>), large enough for a slide.
    Reference: (Dodgson et al. 2009, §5.5.2.1 Dominance)
    """
    note = (f"Filled, joined: the Pareto front (no other strategy has at least the same coverage and {name}, and "
            "more of one). Hollow: dominated; the dotted line goes to the nearest strategy dominating it. "
            "'A = B': same map.")
    rows, screening = [], {}
    fig, axes = case_grid(len(keys))
    for ax, k in zip(axes, keys): # k is (region, validation_set)
        case_rows, screening[k] = pareto_rows(tables[k], k, metric)
        rows += case_rows
        draw_pareto_panel(ax, tables[k], k, name, colors, screening[k])
        ax.set_title(case_name(k), loc='left', fontsize=10)
    fig.suptitle(f"Step 2 · Pareto screening: coverage vs {name}", x=0.01, ha='left', fontsize=12)
    add_note(fig, note)
    df = pd.DataFrame(rows)
    write_step(out_dir, f"02_pareto{suffix}", df, fig)

    plot_pareto_overlay(tables, keys, name, suffix, colors, screening, out_dir)
    return df


def plot_pareto_overlay(tables, keys, name, suffix, colors, screening, out_dir):
    """Second figure of step 2, for slides: the fronts of all cases on one plot. Points coloured by strategy
    (filled: on the front, hollow: dominated), one front line per case (solid: SRSVal, dashed: other sets),
    labelled with the case at its coverage end."""
    fig, ax = plt.subplots(figsize=(10, 6.5), layout="constrained")
    labels, used = [], set()
    for k in keys:
        t = tables[k]
        cov, acc, reps, front, dom, position = screening[k]
        f_sorted = sorted(front, key=lambda i: cov[i])
        ax.plot(cov[f_sorted] * 100, acc[f_sorted] * 100, color=INK_2, linewidth=1.2, alpha=0.8, zorder=2,
                linestyle='-' if k[1] == 'SRSVal' else '--')
        for i in reps:
            thr = t.at[i, 'threshold']
            used.add(thr)
            if i in position:
                ax.scatter(cov[i] * 100, acc[i] * 100, s=50, color=colors[thr], edgecolor=SURFACE, linewidth=1, zorder=4)
            else:
                ax.scatter(cov[i] * 100, acc[i] * 100, s=40, facecolor=SURFACE, edgecolor=colors[thr], linewidth=1.2,
                           zorder=3)
        end = f_sorted[-1]  # the coverage end of the front carries the case name
        labels.append(ax.annotate(case_name(k), (cov[end] * 100, acc[end] * 100), xytext=(7, 0),
                                  textcoords='offset points', fontsize=8.5, va='center', color=INK_2, zorder=5,
                                  bbox=dict(facecolor=SURFACE, edgecolor='none', pad=0.6, alpha=0.85)))
    repel_labels(ax, labels)
    ax.set_xlabel("Raster coverage (%)")
    ax.set_ylabel(f"Validation {name} (%)")
    style_panel(ax)
    handles = ([plt.Line2D([], [], marker='o', ls='', color=colors[t], label=threshold_display_name(t))
                for t in ordered_thresholds(list(used))]
               + [plt.Line2D([], [], marker='o', ls='', color=MUTED, label="on the front"),  # not INK_2: that is N
                  plt.Line2D([], [], marker='o', ls='', mfc=SURFACE, mec=MUTED, label="dominated"),
                  plt.Line2D([], [], color=INK_2, ls='-', label="front, SRSVal"),
                  plt.Line2D([], [], color=INK_2, ls='--', label="front, Trento")])
    # strategies giving the same map are drawn once, under the first name: list them, per case, under the legend
    same = []
    for k in keys:
        t = tables[k]
        groups = [rep_label(t, t.at[i, 'threshold']) for i in screening[k][2]
                  if (t['duplicate_of'] == t.at[i, 'threshold']).any()]
        if groups:
            same.append(f"{case_name(k)}:\n" + "\n".join(f"  {g}" for g in groups))
    if same:
        blank = plt.Line2D([], [], ls='')
        handles += [blank, blank] + [blank] * len(same)
        labels = [h.get_label() for h in handles[:-(len(same) + 2)]] + ["", "Same map, drawn once:"] + same
    else:
        labels = [h.get_label() for h in handles]
    fig.legend(handles=handles, labels=labels, loc='outside right upper', frameon=False, fontsize=9)
    fig.suptitle(f"Step 2 · Pareto fronts of all cases: coverage vs {name}", x=0.01, ha='left', fontsize=12)
    add_note(fig, textwrap.fill(f"One line per case (region × validation set), joining its Pareto front; the case name "
                                f"is at the coverage end of its front. Filled: on the front; hollow: dominated (no "
                                f"other strategy of that case has at least the same coverage and {name}, and more of "
                                f"one). Strategies giving the same map are shown once.", 160))
    save(fig, out_dir, f"02_pareto_overlay{suffix}")


def step3_normalised(tables, keys, metric, name, suffix, colors, pareto, out_dir):
    """3. Min-max normalisation over each case's Pareto front (the front found in step 2).
    Reference: (Dodgson et al. 2009, §5.6 Step 4: Assessing performance levels (with scoring))
    """
    rows = []
    fig, axes = case_grid(len(keys))
    for ax, k in zip(axes, keys):
        t = tables[k]
        cov, acc = t['coverage'].to_numpy(dtype=float), t[metric].to_numpy(dtype=float)
        p = pareto[pareto['case'] == case_name(k)].set_index('threshold')  # step 2 result of this case
        reps = [i for i in t.index if t.at[i, 'duplicate_of'] == ""]
        front = [i for i in reps if p.at[t.at[i, 'threshold'], 'on_front']]  # the front of step 2
        cov_n, acc_n = normalised(cov, front), normalised(acc, front)
        for i in t.index:
            thr = t.at[i, 'threshold']
            rows.append({'case': case_name(k), 'threshold': thr, 
                         'duplicate_of': t.at[i, 'duplicate_of'], 'on_front': p.at[thr, 'on_front'], 
                         'coverage': cov[i], 'accuracy': acc[i],
                         'coverage_n': cov_n[i], 'accuracy_n': acc_n[i],
                         'coverage_front_min': cov[front].min(), 'coverage_front_max': cov[front].max(),
                         'accuracy_front_min': acc[front].min(), 'accuracy_front_max': acc[front].max()})

        f_sorted = sorted(front, key=lambda i: cov[i])
        ax.plot(cov_n[f_sorted], acc_n[f_sorted], color=INK_2, linewidth=1.2, zorder=2)
        labels = []
        for i in reps:
            thr = t.at[i, 'threshold']
            if i in front:
                ax.scatter(cov_n[i], acc_n[i], s=46, color=colors[thr], edgecolor=SURFACE, linewidth=1, zorder=4)
            else:
                ax.scatter(cov_n[i], acc_n[i], s=34, facecolor=SURFACE, edgecolor=MUTED, linewidth=1, zorder=3)
            labels.append(ax.annotate(rep_label(t, thr), (cov_n[i], acc_n[i]), xytext=(6, 0),
                                      textcoords='offset points', fontsize=6.5, va='center',
                                      color=INK_2 if i in front else MUTED))
        repel_labels(ax, labels)
        ax.set_xlim(min(-0.05, np.nanmin(cov_n[reps]) - 0.05), 1.1)
        ax.set_ylim(min(-0.05, np.nanmin(acc_n[reps]) - 0.05), 1.1)
        ax.set_title(case_name(k), loc='left', fontsize=10)
        ax.set_xlabel("Coverage, normalised")
        ax.set_ylabel(f"{name}, normalised")
        style_panel(ax)
    fig.suptitle(f"Step 3 · Min–max normalisation over the Pareto front (coverage, {name})", x=0.01, ha='left',
                 fontsize=12)
    add_note(fig, "Each criterion is rescaled over the case's Pareto front: 0 = worst and 1 = best on the front. "
                  "Dominated strategies (hollow) can fall below 0. 'A = B': same map.")
    df = pd.DataFrame(rows)
    write_step(out_dir, f"03_normalised{suffix}", df, fig)
    return df


def step4_weights(out_dir):
    """4. The weight scenarios (no figure: the weights are the x-axis of steps 5, 7 and 8).
    The weight w on coverage is swept over [0, 1] (accuracy 1 - w), so no weight has to be chosen.
    """
    df = pd.concat([
                pd.DataFrame({'w_coverage': WEIGHTS, 'w_accuracy': np.round(1 - WEIGHTS, 2), 'grid': 'main'}),
                pd.DataFrame({'w_coverage': BOOT_WEIGHTS, 'w_accuracy': np.round(1 - BOOT_WEIGHTS, 2),'grid': 'bootstrap'})
            ], ignore_index=True)
    write_step(out_dir, "04_weights", df)
    return df


def step5_utilities(tables, keys, metric, name, suffix, colors, order, norm, out_dir):
    """5. SAW and TOPSIS utility of every strategy at every weight, per case.
    
    Reference: Dodgson et al. 2009, Figure 5.1 Step 6
    """
    case_utils = {
        m: {
            k: case_utilities(tables[k], metric, m, WEIGHTS) for k in keys
        } for m in METHODS
    }
    rows = []
    wins = {m: {} for m in METHODS}  # the winner per weight, computed once here and used by the figures
    for m in METHODS:
        for k in keys:
            # get the utilities and winnable strategies for this case and method
            # winnable = candidates to complement N: on the front, not N, more coverage than N (or their duplicates)
            util, winnable, _ = case_utils[m][k]
            win = wins[m][k] = winners(util, winnable, order)
            for thr in util.index:
                for w in WEIGHTS:
                    rows.append({'case': case_name(k), 'method': m, 'w': w, 'threshold': thr,
                                 'utility': util.at[thr, w], 'winnable': bool(winnable[thr]), 'winner': win[w] == thr})

    # the front and normalisation inside case_utilities() are the same as in steps 2-3 (same functions, same data)
    write_step(out_dir, f"05_utilities{suffix}", pd.DataFrame(rows))
    for m in METHODS: # plot the utility vs weight for each method (SAW and TOPSIS)
        plot_utilities(case_utils[m], wins[m], m, keys, name, colors, order, out_dir,
                       f"05_utilities{suffix}" if m == 'SAW' else f"05_utilities_{m.lower()}{suffix}")
    plot_iso_utility(norm, wins['SAW'], keys, name, suffix, colors, out_dir) # plot the iso-utility lines for SAW in the normalised plane
    return case_utils


def plot_utilities(case_utils, wins, method, keys, name, colors, order, out_dir, file_name):
    """Figure of step 5: utility vs weight on coverage, one line per front strategy; the upper envelope is the winner."""
    fig, axes = case_grid(len(keys), sharey=True)
    for ax, k in zip(axes, keys):
        util, _, front = case_utils[k]
        win = wins[k]
        for thr in [x for x in order if x in front]:  # every front strategy: thin line
            ax.plot(WEIGHTS, util.loc[thr], color=colors[thr], linewidth=1, alpha=0.6, zorder=2)
        # the upper envelope (utility of the winner at each weight), thick and in the winner's colour,
        # and a strip under the panel with the winner per weight
        weights = list(win.index)
        for _, seg in win.groupby((win != win.shift()).cumsum()):
            thr, ws = seg.iat[0], list(seg.index)
            nxt = weights.index(ws[-1]) + 1
            if nxt < len(weights):  # run on to the next weight, where the next winner starts: no gap
                ws.append(weights[nxt])
            ax.plot(ws, [util.at[thr, w] for w in ws], color=colors[thr], linewidth=4.5, alpha=0.9, zorder=3,
                    solid_capstyle='butt')
            ax.broken_barh([(seg.index.min(), seg.index.max() + 0.01 - seg.index.min())], (-0.16, 0.08),
                           color=colors[thr], zorder=3)
        ax.set_ylim(-0.18, 1.05)
        ax.text(1.0, -0.06, "winner", transform=ax.get_yaxis_transform(), ha='right', va='bottom', fontsize=6.5,
                color=MUTED)
        ax.axvline(EQUAL, color=INK_2, linestyle='--', linewidth=1) # vertical line at equal weights (w = 0.5)
        ax.set_title(case_name(k), loc='left', fontsize=10)
        ax.set_xlabel("Weight on coverage, w")
        ax.set_ylabel(f"{method} utility")
        style_panel(ax)
    used = [t for t in order if any(t in case_utils[k][2] for k in keys)]
    strategy_legend(fig, colors, used)
    formula = (f"utility = w · coverage + (1 − w) · {name}, a straight line in w" if method == 'SAW' else
               "utility = relative closeness d⁻ / (d⁺ + d⁻) to the ideal point (1, 1), with weighted distances "
               "d⁺ to (1, 1) and d⁻ to (0, 0)")
    fig.suptitle(f"Step 5 · {method} utility vs weight on coverage (coverage, {name})", x=0.01, ha='left', fontsize=12)
    add_note(fig, f"{method}: {formula}; both criteria min–max normalised over the front. One line per strategy "
                  "on the front (thin). Thick line and the strip at the bottom: the winner at each weight, among the "
                  "candidates to complement N (on the front, more coverage than N; N is always kept and cannot win). "
                  "Dashed vertical line: equal weights (w = 0.5).")
    save(fig, out_dir, file_name)


def plot_iso_utility(norm, wins, keys, name, suffix, colors, out_dir):
    """
    Second figure of step 5: in the normalised plane of step 3, the SAW iso-utility lines for w = 0.25 / 0.5 / 0.75
    (w = weight on coverage). Each line touches the front strategy that SAW picks at that weight.
    """
    fig, axes = case_grid(len(keys))
    for ax, k in zip(axes, keys):
        g = norm[(norm['case'] == case_name(k)) & (norm['duplicate_of'] == "")].set_index('threshold')
        front = g[g['on_front'].astype(bool)].sort_values('coverage_n')
        ax.plot(front['coverage_n'], front['accuracy_n'], color=INK_2, linewidth=1.2, zorder=2)
        ax.scatter(front['coverage_n'], front['accuracy_n'], s=46, color=[colors[t] for t in front.index],
                   edgecolor=SURFACE, linewidth=1, zorder=4)
        lo_x, lo_y = min(-0.05, g['coverage_n'].min() - 0.05), min(-0.05, g['accuracy_n'].min() - 0.05)
        xs = np.linspace(lo_x, 1.1, 50)
        picked = []
        for w, (style, color) in ISO_LINES.items():
            best = wins[k][w]  # the SAW winner at w, from winners() in step 5
            u = saw(front['coverage_n'], front['accuracy_n'], w)
            line = lambda x: (u[best] - w * x) / (1 - w)  # the iso-utility line through the winner
            ax.plot(xs, line(xs), color=color, linestyle=style, linewidth=1.2, zorder=1)
            ax.scatter(front.at[best, 'coverage_n'], front.at[best, 'accuracy_n'], s=120, facecolor='none',
                       edgecolor=INK_2, linewidth=1, zorder=5)
            # label on the line, a little away from the winner; each weight in its own direction so labels do not meet
            x_lab = np.clip(front.at[best, 'coverage_n'] + {0.25: 0.35, 0.5: 0.2, 0.75: -0.07}[w], lo_x + 0.08, 1.0)
            y_lab = line(x_lab)
            if not lo_y + 0.03 <= y_lab <= 1.05:  # off the panel: move along the line back inside
                y_lab = min(max(y_lab, lo_y + 0.03), 1.05)
                x_lab = (u[best] - (1 - w) * y_lab) / w
            ax.text(x_lab, y_lab, f"w = {w}", fontsize=6.5, color=color, ha='left', va='bottom', zorder=6,
                    bbox=dict(facecolor=SURFACE, edgecolor='none', pad=0.5))
            picked.append(f"w = {w}: {threshold_display_name(best)}")
        ax.text(0.98, 0.98, "\n".join(picked), transform=ax.transAxes, ha='right', va='top', fontsize=7,
                color=INK_2, bbox=dict(facecolor=SURFACE, edgecolor=GRID, boxstyle='round,pad=0.3'), zorder=6)
        ax.set_xlim(lo_x, 1.1)
        ax.set_ylim(lo_y, 1.1)
        ax.set_title(case_name(k), loc='left', fontsize=10)
        ax.set_xlabel("Coverage, normalised")
        ax.set_ylabel(f"{name}, normalised")
        style_panel(ax)
    handles = [plt.Line2D([], [], color=color, linestyle=style, linewidth=1.2) for style, color in ISO_LINES.values()]
    fig.legend(handles, [f"w = {w}" + {0.25: " (accuracy weighted more)", 0.5: " (equal weights)",
                                       0.75: " (coverage weighted more)"}[w] for w in ISO_LINES],
               loc='outside right upper', frameon=False, fontsize=8.5, title="Iso-utility line", title_fontsize=9)
    fig.suptitle(f"Step 5 · SAW iso-utility lines on the normalised front (coverage, {name})", x=0.01, ha='left',
                 fontsize=12)
    add_note(fig, "Each line joins the points with the same SAW utility w · coverage + (1 − w) · accuracy at one weight "
                  "w on coverage; it is drawn through the strategy SAW picks at that weight (ringed), and every other "
                  "candidate lies below it. Candidates: front strategies with more coverage than N; N is always kept "
                  "and cannot be picked, so it can lie above the line. Front strategies only.")
    save(fig, out_dir, f"05_iso_utility{suffix}")


def step6_ranking(results, keys, name, suffix, colors, order, out_dir):
    """6. Ranks at equal weights, per case and for all regions (SAW and TOPSIS): the w = 0.5 column of the
    utilities of sweep(). Equal utilities share a rank, so strategies giving the same map get the same rank.

    Reference: Dodgson et al. 2009, Figure 5.1 Step 7
    """
    rows = []
    for m in METHODS:
        for scope in [case_name(k) for k in keys] + [ALL]:
            util, winnable, _ = results[m][scope]
            ranks = util[EQUAL].where(winnable).rank(method='min', ascending=False)  # based on the utility at equal weights, only for winnable strategies, ranks are 1 for the highest utility, 2 for the second highest, etc. Ties get the same rank (min)
            for thr in order:
                rows.append({'scope': scope, 'method': m, 'threshold': thr, 'utility_at_equal_weight': util.at[thr, EQUAL],
                             'winnable': bool(winnable[thr]), 'rank': ranks.get(thr, np.nan)})
    df = pd.DataFrame(rows)

    # figure: rank table, strategies x (cases + all regions), one panel per method; N is never a candidate
    scopes = [case_name(k) for k in keys] + [ALL]
    shown = [t for t in order if df.loc[df['threshold'] == t, 'winnable'].any()]
    fig, axes = plt.subplots(1, len(METHODS), figsize=(len(METHODS) * (1.0 * len(scopes) + 1.2) + 2,
                                                       0.5 * len(shown) + 2.8), layout="constrained", sharey=True)
    for i, (ax, m) in enumerate(zip(axes, METHODS)):
        g = df[df['method'] == m]
        rank = g.pivot(index='threshold', columns='scope', values='rank').reindex(index=shown, columns=scopes)
        utility = g.pivot(index='threshold', columns='scope', values='utility_at_equal_weight').reindex(
            index=shown, columns=scopes)
        worst = np.nanmax(rank.to_numpy())
        shade = (worst - rank) / (worst - 1) if worst > 1 else rank * 0 + 1  # rank 1 darkest
        texts = [["–" if np.isnan(r) else f"#{int(r)}\n{u:.3f}" for r, u in zip(rr, uu)]
                 for rr, uu in zip(rank.to_numpy(), utility.to_numpy())]
        shade.index = [threshold_display_name(t) for t in shown]
        draw_heatmap(ax, shade, {s: s for s in scopes}, heat_cmap(), i == 0, True, vmax=1.0, fontsize=7.5,
                     muted=rank.isna().to_numpy(), texts=texts)
        ax.axvline(len(scopes) - 1.5, color=INK_2, linewidth=1.5)  # cases | all regions
        ax.set_title(m, loc='left', fontsize=11)
    fig.suptitle(f"Step 6 · Ranking at equal weights, w = 0.5 (coverage, {name})", x=0.01, ha='left', fontsize=12)
    add_note(fig, "Each cell: rank and utility at w = 0.5 of a candidate to complement N (on the front, more coverage "
                  f"than N); darker = better rank. '–': not a candidate in that case. \nLast column: {ALL.lower()} "
                  "(utility weighted over all cases). N is always kept and is not ranked. \nEqual utilities share a rank: "
                  "strategies giving the same map, or the two ends of a front, which both score 0.5.")
    write_step(out_dir, f"06_ranking{suffix}", df, fig)
    return df


def draw_weight_stability(ax, results, scopes, colors):
    """Left panel of step 7: the SAW winner at each weight, one row per scope (cases, then all regions)."""
    for y, scope in enumerate(scopes):
        win = results['SAW'][scope][2]
        for _, seg in win.groupby((win != win.shift()).cumsum()):
            w0, w1 = seg.index.min(), seg.index.max() + 0.01
            ax.broken_barh([(w0, w1 - w0)], (y - 0.38, 0.76), color=colors[seg.iat[0]], edgecolor='none')
    ax.axvline(EQUAL, color=INK_2, linestyle='--', linewidth=1)
    ax.axhline(len(scopes) - 1.5, color=AXIS, linewidth=1)
    ax.set_yticks(range(len(scopes)), scopes, fontsize=8.5)
    ax.get_yticklabels()[-1].set_fontweight('bold')
    ax.set_ylim(len(scopes) - 0.5, -0.5)
    ax.set_xlim(0, 1.01)
    ax.set_xlabel("Weight on coverage, w")
    ax.set_title("Weight stability: winner per weight (SAW)", loc='left', fontsize=11)
    style_axes(ax)


def draw_rank_acceptability(axr, acceptability, order):
    """Right panel of step 7: share of the weights at each rank (all regions, SAW), with the winning frequency
    (rank 1) and the top-3 acceptability written out per candidate."""
    ra = acceptability[acceptability['method'] == 'SAW'].pivot(index='threshold', columns='rank', values='share_of_weights')
    ra = ra.reindex([t for t in order if t in ra.index])
    # ranks 1-3 in dark to light greys (not blue: MixOAMajor (0.67) is blue), all lower ranks together in the
    # lightest grey (every rank is in the CSV)
    groups = [("rank 1", [1], INK_2), ("rank 2", [2], MUTED), ("rank 3", [3], "#b9b7b0"),
              ("rank 4+", [r for r in ra.columns if r >= 4], GRID)]
    left = np.zeros(len(ra))
    for label, ranks, color in groups:
        vals = ra[[r for r in ranks if r in ra.columns]].sum(axis=1).to_numpy() * 100
        axr.barh(range(len(ra)), vals, left=left, height=0.62, label=label, color=color, edgecolor=SURFACE,
                 linewidth=0.8)
        left += vals
    # the two numbers that answer different questions, written out per candidate: how often it is the best
    # (winning frequency, rank 1) and how often it is among the best three (top-3 acceptability)
    rank1, top3 = ra.get(1, 0) * 100, ra[[r for r in (1, 2, 3) if r in ra.columns]].sum(axis=1) * 100
    for x, header, values in ((106, "rank 1", rank1), (122, "top 3", top3)):
        axr.text(x, -0.85, header, ha='center', va='bottom', fontsize=8.5, color=INK_2, fontweight='bold')
        for y, v in enumerate(values):
            axr.text(x, y, f"{v:.0f}%", ha='center', va='center', fontsize=8.5, color=INK_2)
    axr.set_yticks(range(len(ra)), [threshold_display_name(t) for t in ra.index], fontsize=8.5)
    axr.set_ylim(len(ra) - 0.5, -1.0)
    axr.set_xlim(0, 130)
    axr.set_xticks(range(0, 101, 20))
    axr.set_xlabel("Share of the weights w = 0, 0.01, …, 1 (%)")
    axr.set_title(f"Rank acceptability: {ALL.lower()}, {len(ra)} candidates (SAW)", loc='left', fontsize=11)
    axr.legend(loc='upper center', bbox_to_anchor=(0.5, -0.12), fontsize=8, frameon=False, ncol=4)
    style_axes(axr)


def step7_sensitivity(results, keys, name, suffix, colors, order, tables, out_dir):
    """7. Weight stability intervals (cases, all regions) and rank acceptability (all regions).
    
    Reference: Dodgson et al. 2009, Figure 5.1 Step 8
    """
    scopes = [case_name(k) for k in keys] + [ALL] # each case and all regions together
    # 1. weight stability intervals: for each method and scope, the intervals of weights at which each strategy is the winner
    rows = []
    for m in METHODS: # for each method (SAW and TOPSIS)
        for scope in scopes: # for each scope (case or all regions)
            iv = weight_intervals(results[m][scope][2]) # results[m][scope] = (util, winnable, win)
            for thr, r in iv.iterrows():
                rows.append({'scope': scope, 'method': m, 'threshold': thr, **r.to_dict()})
    intervals = pd.DataFrame(rows)
    # 2. rank acceptability: for each method, the share of weights at which each strategy has each rank, over all regions
    acc_rows = []
    for m in METHODS:
        util, winnable, _ = results[m][ALL] # get the utilities and winnable strategies for all regions
        ra = rank_acceptability(util, winnable, order)
        for thr, r in ra.iterrows():
            for rank, share in r.items():
                acc_rows.append({'scope': ALL, 'method': m, 'threshold': thr, 'rank': rank, 'share_of_weights': share})
    acceptability = pd.DataFrame(acc_rows)

    used = [t for t in order if any((results['SAW'][s][2] == t).any() for s in scopes)]
    same = []
    for k in keys:
        for thr in results['SAW'][case_name(k)][2].unique():
            if (tables[k]['duplicate_of'] == thr).any():
                same.append(f"{case_name(k)}: {rep_label(tables[k], thr)}")
    stability_note = ("Weight stability intervals: the strategy that wins at each weight w on coverage (SAW), per case "
                      "and for all regions (every region weighted equally). Dashed vertical line: equal weights "
                      "(w = 0.5). A straight front jumps from one end to the other at a single weight."
                      + (f" Same map, shown under the first name: {'; '.join(same)}." if same else ""))
    acceptability_note = ("Rank acceptability (Lahdelma et al. 1998): share of the weights at which a candidate has each "
                          "rank, on the utility over all regions (every region weighted equally), not per case. "
                          "Candidates: strategies on the Pareto front with more coverage than N in at least one case; "
                          "N, always kept, is not ranked. Rank 1 = winning frequency; top 3 = ranks 1 to 3 "
                          "(competitive, not necessarily the best). Ties share a rank.")

    # both panels side by side, then each panel on its own (for slides)
    fig, (ax, axr) = plt.subplots(1, 2, figsize=(14, 0.42 * len(scopes) + 2.8), layout="constrained",
                                  gridspec_kw={'width_ratios': [1.35, 1]})
    draw_weight_stability(ax, results, scopes, colors)
    draw_rank_acceptability(axr, acceptability, order)
    strategy_legend(fig, colors, used, title="Winner")
    fig.suptitle(f"Step 7 · Sensitivity to the weights (coverage, {name})", x=0.01, ha='left', fontsize=12)
    add_note(fig, textwrap.fill("Left: " + stability_note, 230) + "\n" + textwrap.fill("Right: " + acceptability_note, 230))
    save(fig, out_dir, f"07_sensitivity{suffix}")

    fig, ax = plt.subplots(figsize=(9, 0.42 * len(scopes) + 2.4), layout="constrained")
    draw_weight_stability(ax, results, scopes, colors)
    ax.set_title("")  # the figure title says it
    strategy_legend(fig, colors, used, title="Winner")
    fig.suptitle(f"Step 7 · Weight stability: winner per weight (SAW, coverage vs {name})", x=0.01, ha='left',
                 fontsize=12)
    add_note(fig, textwrap.fill(stability_note, 140))
    save(fig, out_dir, f"07_weight_stability{suffix}")

    fig, axr = plt.subplots(figsize=(8, 0.5 * len(used) + 3.2), layout="constrained")
    draw_rank_acceptability(axr, acceptability, order)
    n_candidates = acceptability.loc[acceptability['method'] == 'SAW', 'threshold'].nunique()
    axr.set_title("")  # the figure title says it
    fig.suptitle(f"Step 7 · Rank acceptability: {ALL.lower()}, {n_candidates} candidates (SAW, coverage vs {name})",
                 x=0.01, ha='left', fontsize=12)
    add_note(fig, textwrap.fill(acceptability_note, 125))
    save(fig, out_dir, f"07_rank_acceptability{suffix}")

    write_step(out_dir, f"07_weight_intervals{suffix}", intervals)
    write_step(out_dir, f"07_rank_acceptability{suffix}", acceptability)
    return intervals, acceptability


def draw_accuracy_ci(axes, acc_ci, colors, order):
    """
    Validation accuracy of every strategy with its 95 % bootstrap interval, one small panel per case (axes sharing
    x and y, one per case in the order of acc_ci; axis labels are left to the caller).
    """
    cases = list(dict.fromkeys(acc_ci['case']))
    strategies = [t for t in order if t in set(acc_ci['threshold'])]   # every bootstrapped strategy
    n_of = acc_ci.groupby('case', sort=False)['n_validation'].first()
    for ax, case in zip(axes, cases):
        g = acc_ci[acc_ci['case'] == case].set_index('threshold').reindex(strategies)
        for y, (thr, r) in enumerate(g.iterrows()):
            ax.errorbar(r['estimate'] * 100, y, xerr=[[(r['estimate'] - r['ci_low']) * 100],
                                                      [(r['ci_high'] - r['estimate']) * 100]],
                        fmt='o', color=colors[thr], markersize=3.5, capsize=2, linewidth=1.2)
        ax.set_title(f"{case} (n = {n_of[case]})", loc='left', fontsize=9)
        style_panel(ax)
        ax.yaxis.grid(False)
        ax.tick_params(labelsize=8)   # the same size in every panel (shared axes do not copy it)
    # shared x axis from a round value below the lowest interval to 100 %, ticks every 10 or 20 points, 100 included
    low = np.floor(np.nanmin(acc_ci['ci_low']) * 10) * 10
    step = 10 if 100 - low <= 30 else 20
    axes[0].set_xticks(np.arange(100, low - 1e-9, -step)[::-1])
    axes[0].set_xlim(low - 2, 102)
    axes[0].set_yticks(range(len(strategies)), [threshold_display_name(t) for t in strategies])
    axes[0].set_ylim(len(strategies) - 0.5, -0.5)


def step8_robustness(results, boot, acc_ci, regions, name, suffix, colors, order, out_dir):
    """
    8. Two figures:
      - 08_robustness: global utility per weight (all regions) and the winner per weight, all regions and
        leave-one-region-out;
      - 08_bootstrap: the bootstrap of the validation samples, i.e. the share of replicates won per weight and the
        validation accuracy of every strategy in every case with its 95 % bootstrap interval (08_accuracy_ci.csv).
    """
    scopes = [ALL] + [f"Without {region_name(r)}" for r in regions]
    rows = []
    for m in METHODS:
        for scope in scopes:
            util, winnable, win = results[m][scope]
            for thr in util.index:
                for w in WEIGHTS:
                    rows.append({'scope': scope, 'method': m, 'w': w, 'threshold': thr, 'utility': util.at[thr, w],
                                 'winnable': bool(winnable[thr]), 'winner': win[w] == thr})
    global_df = pd.DataFrame(rows)
    boot_df = (boot.rename_axis('threshold').reset_index().melt(id_vars='threshold', var_name='w',
                                                                  value_name='share_of_replicates')
               if boot is not None else pd.DataFrame(columns=['threshold', 'w', 'share_of_replicates']))
    write_step(out_dir, f"08_global_utility{suffix}", global_df)

    # 08_robustness: utility per weight | winner per weight (all regions and leave-one-region-out)
    fig, (ax_u, ax_w) = plt.subplots(1, 2, figsize=(13, 5), layout="constrained",
                                     gridspec_kw={'width_ratios': [1, 1.15]})
    util, winnable, _ = results['SAW'][ALL]
    envelope = util.where(winnable, -np.inf, axis=0).max(axis=0)
    ax_u.plot(WEIGHTS, envelope, color=INK_2, linewidth=5, alpha=0.25, zorder=1, solid_capstyle='butt')
    for thr in [t for t in order if winnable.get(t, False)]:
        ax_u.plot(WEIGHTS, util.loc[thr], color=colors[thr], linewidth=1.4, zorder=2)
    ax_u.axvline(EQUAL, color=INK_2, linestyle='--', linewidth=1)
    ax_u.set_ylabel("Global SAW utility")
    ax_u.set_xlabel("Weight on coverage, w")
    ax_u.set_title(f"{ALL}: utility per weight", loc='left', fontsize=11)
    style_panel(ax_u)
    for y, scope in enumerate(scopes):
        win = results['SAW'][scope][2]
        for _, seg in win.groupby((win != win.shift()).cumsum()):
            w0, w1 = seg.index.min(), seg.index.max() + 0.01
            ax_w.broken_barh([(w0, w1 - w0)], (y - 0.38, 0.76), color=colors[seg.iat[0]], edgecolor='none')
    ax_w.axvline(EQUAL, color=INK_2, linestyle='--', linewidth=1)
    ax_w.set_yticks(range(len(scopes)), scopes, fontsize=8.5)
    ax_w.set_ylim(len(scopes) - 0.5, -0.5)
    ax_w.set_xlim(0, 1.01)
    ax_w.set_xlabel("Weight on coverage, w")
    ax_w.set_title("Winner per weight: all regions and leave-one-region-out", loc='left', fontsize=11)
    style_axes(ax_w)
    used = [t for t in order if winnable.get(t, False) or any((results['SAW'][s][2] == t).any() for s in scopes)]
    strategy_legend(fig, colors, used)
    fig.suptitle(f"Step 8 · Across regions (SAW, coverage vs {name})", x=0.01, ha='left', fontsize=12)
    add_note(fig, "Every region has the same weight, shared by its validation sets. Leave-one-region-out repeats the "
                  "aggregation without each region.\nGrey band: the winner's utility. Dashed vertical lines: equal "
                  "weights (w = 0.5).")
    save(fig, out_dir, f"08_robustness{suffix}")

    # 08_bootstrap: share of replicates won per weight | accuracy with its 95 % interval, one small panel per case
    write_step(out_dir, f"08_bootstrap{suffix}", boot_df)
    if boot is None:
        return global_df
    cases = list(dict.fromkeys(acc_ci['case']))
    ncols = min(4, len(cases))
    nrows = int(np.ceil(len(cases) / ncols))
    fig = plt.figure(figsize=(14, max(6.5, 3.0 * nrows + 1.2)), layout="constrained")
    grid = fig.add_gridspec(1, 2, width_ratios=[1, 2.3])
    ax_b = fig.add_subplot(grid[0, 0])
    cells = grid[0, 1].subgridspec(nrows, ncols)
    ax_a = [fig.add_subplot(cells[0, 0])]
    ax_a += [fig.add_subplot(cells[i // ncols, i % ncols], sharex=ax_a[0], sharey=ax_a[0])
             for i in range(1, len(cases))]
    shares = boot.loc[boot.max(axis=1) > 0]
    # steps, not lines: each grid weight holds its share up to half-way to the next (no interpolation between them)
    ax_b.stackplot(shares.columns, shares.to_numpy() * 100, colors=[colors[t] for t in shares.index], alpha=0.9,
                   step='mid')
    ax_b.axvline(EQUAL, color=INK_2, linestyle='--', linewidth=1)
    ax_b.set_xlim(0, 1)
    ax_b.set_ylim(0, 100)
    ax_b.set_xlabel("Weight on coverage, w")
    ax_b.set_ylabel("Bootstrap replicates (%)")
    ax_b.set_title("Winner in the bootstrap replicates\n(all regions, every region weighted equally)", loc='left',
                   fontsize=10)
    ax_b.yaxis.grid(True, color=GRID, linewidth=0.8)
    style_axes(ax_b)
    draw_accuracy_ci(ax_a, acc_ci, colors, order)
    for i, ax in enumerate(ax_a):
        ax.tick_params(labelleft=i % ncols == 0)
        last_in_column = i + ncols >= len(cases)   # nothing below it
        ax.tick_params(labelbottom=last_in_column)
        if last_in_column:
            ax.set_xlabel(f"Validation {name} (%)", fontsize=9)
    strategies = [t for t in order if t in set(acc_ci['threshold'])]
    handles = [plt.Rectangle((0, 0), 1, 1, color=colors[t]) for t in strategies]
    labels = [threshold_display_name(t) for t in strategies]
    if len(cases) < nrows * ncols:   # the legend goes into the first empty cell
        ax_leg = fig.add_subplot(cells[len(cases) // ncols, len(cases) % ncols])
        ax_leg.axis('off')
        ax_leg.legend(handles, labels, loc='center', frameon=False, fontsize=8.5, title="Strategy",
                      title_fontsize=9)
    else:
        fig.legend(handles, labels, loc='outside right upper', frameon=False, fontsize=8.5, title="Strategy",
                   title_fontsize=9)
    fig.suptitle(f"Step 8 · Bootstrap of the validation samples (coverage vs {name})", x=0.01, ha='left',
                 fontsize=12)
    add_note(fig, textwrap.fill(
        "Bootstrap: in every replicate the n validation points of each case are drawn at "
        "random with replacement (the same draw for every strategy, fixed seed). Left: the accuracy, front and "
        f"utilities are recomputed ({ALL.lower()}, SAW, weight step {BOOT_WEIGHTS[1]:g}) with coverage fixed; share "
        "of the replicates won by each strategy. Right: validation accuracy per case (dot) and its 95 % percentile "
        "interval over the replicates (bar); strategies giving the same map have the same values. Coverage is fixed, "
        "so this is the uncertainty from the finite validation sample only. Dashed line: equal weights (w = 0.5).",
        200))
    write_step(out_dir, f"08_accuracy_ci{suffix}", acc_ci)
    save(fig, out_dir, f"08_bootstrap{suffix}")
    return global_df


def step9_rules(results, boot, regions, name, order, coverage_mean):
    """9. The winner of every decision rule, all regions and each leave-one-region-out run (rows of 09_rules)."""
    rule_rows = []
    for scope in [ALL] + [f"Without {region_name(r)}" for r in regions]: # for each scope (all regions and leave-one-region-out)
        for method in METHODS: # for each method (SAW and TOPSIS)
            util, winnable, win = results[method][scope] # get the utilities, winnable strategies and winners for this method and scope
            for rule, (thr, detail) in decision_rules(util, winnable, win, order, coverage_mean).items():
                rule_rows.append({'metric': name, 'method': method, 'rule': rule, 'scope': scope,
                                  'winner': thr, 'winner_label': threshold_display_name(thr) if thr else '-',
                                  'detail': detail,
                                  'bootstrap_share': (boot.at[thr, EQUAL] if boot is not None and thr
                                                      and method == 'SAW' and scope == ALL
                                                      and rule == PRIMARY else np.nan)})
    return rule_rows


def plot_rules(rules, colors, out_dir, file_name="09_rules", subtitle=""):
    """Figure of step 9: winners per rule (rows) and scope (columns), one panel per accuracy metric. The primary rule
    (equal weights) comes first, in bold; each cell gives the winner and the rule's detail. Called with all rules
    (09_rules) and with the rules of one method and one accuracy metric (09_rules_<method><suffix>)."""
    metrics = list(dict.fromkeys(rules['metric']))
    methods = list(dict.fromkeys(rules['method']))
    scopes = list(dict.fromkeys(rules['scope']))
    row_keys = sorted(dict.fromkeys(zip(rules['method'], rules['rule'])), key=lambda mr: mr[1] != PRIMARY)  # stable
    width = 7.5 * len(metrics) + (0 if len(methods) > 1 else 1)
    fig, axes = plt.subplots(1, len(metrics), figsize=(width, 0.62 * len(row_keys) + 2.4),
                             layout="constrained", sharey=True, squeeze=False)
    for ax, metric in zip(axes[0], metrics):
        g = rules[rules['metric'] == metric].set_index(['method', 'rule', 'scope'])
        for y, (method, rule) in enumerate(row_keys):
            for x, scope in enumerate(scopes):
                r = g.loc[(method, rule, scope)]
                thr = r['winner']
                color = colors.get(thr, SURFACE) if isinstance(thr, str) else SURFACE
                ax.add_patch(plt.Rectangle((x - 0.48, y - 0.45), 0.96, 0.9, facecolor=color, edgecolor='none'))
                detail = r['detail'] + (f"\nbootstrap {r['bootstrap_share']:.0%}" if pd.notna(r['bootstrap_share']) else "")
                ax.text(x, y, f"{r['winner_label']}\n{detail}", ha='center', va='center', fontsize=6.5,
                        linespacing=1.3, color=text_color_on(color) if isinstance(thr, str) else MUTED,
                        fontweight='bold' if rule == PRIMARY else 'normal')
        ax.set_xlim(-0.5, len(scopes) - 0.5)
        ax.set_ylim(len(row_keys) - 0.5, -0.5)
        ax.axhline(sum(r == PRIMARY for _, r in row_keys) - 0.5, color=INK_2, linewidth=1.2)  # primary | others
        ax.set_xticks(range(len(scopes)), [s.replace(" (equal weight)", "") for s in scopes], rotation=25, ha='right',
                      fontsize=8)
        ax.set_yticks(range(len(row_keys)), [(f"{m} · " if len(methods) > 1 else "") + r
                                             + (" (primary)" if r == PRIMARY else "") for m, r in row_keys], fontsize=8)
        for label, (_, r) in zip(ax.get_yticklabels(), row_keys):
            label.set_fontweight('bold' if r == PRIMARY else 'normal')
        ax.set_title(f"Accuracy: {metric}", loc='left', fontsize=11)
        style_axes(ax)
    fig.suptitle(f"Step 9 · Recommendation: the winner of each decision rule{subtitle}", x=0.01, ha='left',
                 fontsize=12)
    note = ("Columns: all regions, then each leave-one-region-out run. N is always kept; the winner is the strategy "
            "that complements it.\nPrimary rule: equal weights, with the range of w over which its winner stays the "
            "winner (and, SAW all regions, the share of bootstrap replicates it wins). \nWidest weight range: the "
            "candidate that wins the most weights. Except the two ends: the same without the winners at w = 0 and "
            "w = 1, which win the extreme weights by construction.\nTop 3: the candidate ranked in the top 3 at the "
            "most weights (rank acceptability).")
    add_note(fig, textwrap.fill(note, int(width * 19)))  # wrapped to the figure width
    save(fig, out_dir, file_name)


# --------------------------------------------------------------------- main ----

def same_maps(t, preds):
    """
    duplicate_of per strategy (row of t): the earlier strategy, N first, whose map this one repeats, or ''.
    Same map = raster coverage within COVERAGE_TOL and identical predictions on every validation sample,
    including which samples have no label. preds: samples x strategies, columns in the order of t's rows.
    """
    thresholds = list(t['threshold'])
    if preds.shape[1] != len(thresholds):
        raise ValueError("the predictions do not have one column per strategy")
    col = {thr: k for k, thr in enumerate(thresholds)}
    cov = dict(zip(thresholds, t['coverage']))
    order = [ANCHOR] + [thr for thr in thresholds if thr != ANCHOR]
    dup = {}
    for i, a in enumerate(order):
        if a in dup: # a is already known to be a duplicate of an earlier strategy, so it cannot be the original of any later strategy
            continue
        for b in order[i + 1:]:
            if b not in dup and abs(cov[a] - cov[b]) <= COVERAGE_TOL and \
                    np.array_equal(preds[:, col[a]], preds[:, col[b]], equal_nan=True):
                dup[b] = a
    return [dup.get(thr, "") for thr in thresholds]


def load_inputs(input_dirs, year, label_col):
    """
    For every case = (region, validation set): the case table (one row per strategy: coverage, validation
    accuracy, duplicate_of) and the validation samples (truth, predictions) used by same_maps and the
    bootstrap. The samples come from case_table, which reproduces the evaluation's 70 / 30 split on
    samples_full_with_pred.geojson and checks them against threshold_metrics.csv.
    """
    found = find_cases(input_dirs, year)
    if not found:
        raise SystemExit("No cases found.")
    tables, samples = {}, {}
    for key, c in found.items():
        tables[key], samples[key] = case_table(key[0], key[1], c['report'], c['nodata'], label_col)
        if samples[key] is None:
            raise ValueError(f"{key}: no validation samples; this script needs an evaluation run with --test-size 1 "
                             "and its samples_full_with_pred.geojson")
        if tables[key]['coverage'].isna().any():  # coverage is a criterion: every strategy needs it
            raise ValueError(f"{key}: no raster coverage for some strategies")
        # identify strategies giving the same map (coverage within COVERAGE_TOL and identical predictions on every
        # validation sample, including which samples have no label)
        tables[key]['duplicate_of'] = same_maps(tables[key], samples[key][1])  # strategies giving the same map
    return tables, samples


def main():
    # parse arguments and load the case tables
    parser = argparse.ArgumentParser(description="Pareto front + MCDA choice of the MOLCOPA strategy complementing N.")
    parser.add_argument("--input_dirs", nargs="+", required=True, help="Same as aggregate_molcopa_results.py.")
    parser.add_argument("--out_dir", required=True, type=Path, help="The step outputs go to <out_dir>/mcda/.")
    parser.add_argument("--year", type=int, default=2019, help="Year with point evaluation (default 2019).")
    parser.add_argument("--label_col", default=None, help="Reference label column of the sample GeoJSONs (auto).")
    parser.add_argument("--n_bootstrap", type=int, default=N_BOOTSTRAP)
    args = parser.parse_args()
    out_dir = args.out_dir / "mcda"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 0. Load the case tables and identify strategies giving the same map
    tables, samples = load_inputs(args.input_dirs, args.year, args.label_col)
    # save the tables and samples
    for k, t in tables.items():
        write_step(out_dir, f"00_case_table_{case_name(k)}", t)
    for k, (truth, preds) in samples.items():
        # one row per validation sample: reference code, then the prediction of every strategy (NaN = no label);
        # the columns of preds follow the rows of the case table
        df = pd.DataFrame(preds, columns=[f"pred_{thr}" for thr in tables[k]['threshold']])
        df.insert(0, 'truth', truth)
        write_step(out_dir, f"00_case_samples_{k[0]}_{k[1]}", df)
        
    keys = list(tables)                       # cases: (region, validation set)
    regions = sorted({k[0] for k in keys}) # sort keys by region
    # fixed strategy order, N first: ties go to the earlier strategy, so a map shared with N is shown as N
    ordered_strategies = [ANCHOR] + [t for t in ordered_thresholds(pd.concat(tables.values())['threshold'].unique()) if t != ANCHOR]
    coverage_mean = pd.concat(tables.values()).groupby('threshold')['coverage'].mean().to_dict()  # rule tie-break
    colors = strategy_colors(ordered_strategies)

    # main loop: steps 1–9 for each accuracy metric (OA, then macro-F1)
    with plt.rc_context(RC):
        step1_decision_matrix(tables, keys, out_dir)                        # both accuracy metrics at once
        # step 4 runs here, before steps 2-3, only because it does not depend on the accuracy metric: it writes the
        # weight grid (the constant WEIGHTS) once. The weights are first used in step 5, inside the loop below.
        step4_weights(out_dir)
        rule_rows = []
        for suffix, (metric, _, name) in METRICS.items():                   # OA, then macro-F1
            pareto = step2_pareto(tables, keys, metric, name, suffix, colors, out_dir)
            norm = step3_normalised(tables, keys, metric, name, suffix, colors, pareto, out_dir)
            case_utils = step5_utilities(tables, keys, metric, name, suffix, colors, ordered_strategies, norm, out_dir)
            results = {m: sweep(case_utils[m], keys, regions, ordered_strategies) for m in METHODS}  # winners per scope and w
            step6_ranking(results, keys, name, suffix, colors, ordered_strategies, out_dir)
            step7_sensitivity(results, keys, name, suffix, colors, ordered_strategies, tables, out_dir)
            boot, boot_accuracy = (bootstrap_mcda(tables, samples, keys, metric, args.n_bootstrap, ordered_strategies)
                                   if samples else (None, None))
            acc_ci = accuracy_ci(boot_accuracy, tables, samples, keys, metric) if samples else None
            step8_robustness(results, boot, acc_ci, regions, name, suffix, colors, ordered_strategies, out_dir)
            rule_rows += step9_rules(results, boot, regions, name, ordered_strategies, coverage_mean)
        rules = pd.DataFrame(rule_rows)
        write_step(out_dir, "09_rules", rules)
        plot_rules(rules, colors, out_dir)
        for suffix, (_, _, name) in METRICS.items():  # and one figure per method and accuracy metric
            for m in METHODS:
                plot_rules(rules[(rules['metric'] == name) & (rules['method'] == m)], colors, out_dir,
                           f"09_rules_{m.lower()}{suffix}", f" ({m}, {name})")

    # winners of every rule, all regions and each leave-one-region-out run
    with pd.option_context('display.width', 250, 'display.max_colwidth', 40):
        for name, g in rules.groupby('metric', sort=False):
            table = g.pivot_table(index=['method', 'rule'], columns='scope', values='winner_label', aggfunc='first',
                                  sort=False)
            print(f"\n[{name}] winner per decision rule (columns: scope)")
            print(table[[ALL] + [c for c in table.columns if c != ALL]].to_string())
            eq = g[(g.method == 'SAW') & (g.scope == ALL) & (g.rule == PRIMARY)].iloc[0]
            print(f"   SAW equal weights: {eq['winner_label']}, stable for {eq['detail']}"
                  + (f", bootstrap {eq['bootstrap_share']:.0%}" if pd.notna(eq['bootstrap_share']) else ""))


if __name__ == "__main__":
    main()
