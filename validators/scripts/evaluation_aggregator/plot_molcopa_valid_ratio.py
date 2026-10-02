#!/usr/bin/env python
"""
Valid pixel ratio figures from the CSVs written by aggregate_molcopa_results.py.

  valid_ratio_dumbbell_<Region> / valid_ratio_dumbbell_all_regions
      overall valid pixel ratio per strategy, one dot per year.
  class_retention_heatmap_<Region> / class_retention_heatmap_all_regions
      share of each class's pixels kept by every strategy, relative to the base
      (loosest) strategy, one panel per year.
  class_share_heatmap_{total,valid}_<Region> / ..._all_regions
  class_share_bars_{total,valid}_<Region> / ..._all_regions
      raw class distribution per strategy, as heatmap and as stacked bars:
      'total' = share of all pixels (with a NoData row/segment), 'valid' = share of the valid pixels.

Every figure is written as PNG and SVG (SVG text stays editable).
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import PercentFormatter

# Strategy families, each from loose to strict.
THRESHOLD_ORDER = [
    'Majority_3_0', 'Majority_3_05', 'Majority_3_067', 'Majority_3_07', 'Majority_3_08', 'Majority_3_09',
    'MixOAMajor_3_067', 'N-1', 'N',
]
BASE_THRESHOLD = 'Majority_3_0'

# Reference palette (light surface): categorical slots in fixed order, one-hue sequential ramp.
SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"
CATEGORICAL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#4a3aa7", "#e34948"]
SEQUENTIAL_BLUE = ["#cde2fb", "#b7d3f6", "#9ec5f4", "#86b6ef", "#6da7ec", "#5598e7", "#3987e5",
                   "#2a78d6", "#256abf", "#1c5cab", "#184f95", "#104281", "#0d366b"]

# Fixed colour per class in the stacked bars. Dict order = stacking order. The first eight follow the
# validated categorical slot order, so neighbouring segments stay distinguishable (also for colour-blind
# readers); the land-cover legend colours fail that check. The palette has only eight hues, so the two
# smallest classes get neutral steps that differ in lightness from everything else: Built-up dark grey,
# Permanent ice and snow light blue.
CLASS_COLORS = {
    'Water': CATEGORICAL[0], 'Grassland': CATEGORICAL[1], 'Wetland': CATEGORICAL[2], 'Cropland': CATEGORICAL[3],
    'Bareland': CATEGORICAL[4], 'Forest': CATEGORICAL[5], 'Shrubland': CATEGORICAL[6],
    'Lichens and mosses': CATEGORICAL[7], 'Built-up': INK_2, 'Permanent ice and snow': SEQUENTIAL_BLUE[2],
}
MUTED_FILL = "#f0efec"  # neutral cell fill for values shown but not to be trusted
NODATA = 'NoData'
SMALL_VALUE_NOTE = "0 = no pixels; values such as 4.7e-3 are non-zero and too small for the cell precision (in %)."
NODATA_COLOR = GRID

RC = {
    "font.family": "sans-serif",
    "font.sans-serif": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
    "svg.fonttype": "none",
    "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE,
    "savefig.facecolor": SURFACE,
    "text.color": INK,
    "axes.labelcolor": INK_2,
    "xtick.color": INK_2,
    "ytick.color": INK_2,
    "axes.edgecolor": AXIS,
    "font.size": 10,
}


def ordered_thresholds(present):
    present = set(present)
    known = [t for t in THRESHOLD_ORDER if t in present]
    return known + sorted(present - set(known))


def region_name(region):
    return str(region).replace('_', ' ')


def year_labels(years, areas):
    """'2019 (10 m)' when the pixel size can be derived from the class areas, else '2019'."""
    labels = {year: str(year) for year in years}
    if areas is not None and not areas.empty:
        a = areas[areas['pixels'] > 0]
        size = np.sqrt(a['area_ha'] * 1e4 / a['pixels']).round()
        for year, sizes in size.groupby(a['year']):
            labels[year] = f"{year} ({'/'.join(f'{s:g}' for s in sorted(sizes.unique()))} m)"
    return labels


def year_colors(years):
    if len(years) > len(CATEGORICAL):
        raise ValueError(f"{len(years)} years exceed the {len(CATEGORICAL)} categorical colors")
    return {year: CATEGORICAL[i] for i, year in enumerate(years)}


def save(fig, out_dir, name):
    for ext in ("png", "svg"):
        fig.savefig(out_dir / f"{name}.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"-> Saved: {out_dir / name}.png/.svg")


def style_axes(ax):
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(length=0)


# ---------------------------------------------------------------- dumbbell ----

def draw_dumbbell(ax, df_region, thresholds, thr_labels, years, colors, ylabels):
    pivot = df_region.pivot_table(index='threshold', columns='year', values='valid_ratio').reindex(thresholds)
    rows = np.arange(len(thresholds))

    # Where the years (nearly) coincide, spread the dots vertically so none is hidden.
    spread = (pivot.max(axis=1) - pivot.min(axis=1)).to_numpy() < 0.015
    present = [y for y in years if y in pivot.columns]
    offsets = {y: (np.linspace(-0.14, 0.14, len(present))[k] if len(present) > 1 else 0.0)
               for k, y in enumerate(present)}

    for i, thr in enumerate(thresholds):
        values = pivot.loc[thr].dropna()
        if len(values) > 1 and not spread[i]:
            ax.plot([values.min(), values.max()], [i, i], color=AXIS, linewidth=2,
                    solid_capstyle='round', zorder=1)
    for year in present:
        ax.scatter(pivot[year], rows + np.where(spread, offsets[year], 0.0), s=70, color=colors[year],
                   edgecolor=SURFACE, linewidth=1.5, zorder=3)

    # Value labels outside each pair: lowest value to the left, highest to the right, any others above.
    # The top row also names the year, as the direct label for the series.
    for i, thr in enumerate(thresholds):
        values = pivot.loc[thr].dropna().sort_values(kind='stable')
        for k, (year, value) in enumerate(values.items()):
            y = i + (offsets[year] if spread[i] else 0.0)
            text = f"{value:.2%}"
            if len(values) > 1 and k == 0:
                offset, ha, va = (-7, 0), 'right', 'center'
                text = f"{year}  {text}" if i == 0 else text
            elif len(values) == 1 or k == len(values) - 1:
                offset, ha, va = (7, 0), 'left', 'center'
                text = f"{text}  {year}" if i == 0 else text
            else:
                offset, ha, va = (0, 7), 'center', 'bottom'
            ax.annotate(text, (value, y), xytext=offset, textcoords="offset points",
                        ha=ha, va=va, fontsize=8, color=INK_2)

    ax.set_yticks(rows, [thr_labels[t] for t in thresholds])
    ax.tick_params(labelleft=ylabels)
    ax.set_ylim(len(thresholds) - 0.5, -0.7)
    ax.set_xlim(0, 1.1)  # headroom for labels of values near 100%
    ax.set_xticks(np.linspace(0, 1, 6))
    ax.xaxis.set_major_formatter(PercentFormatter(1.0))
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axes(ax)


def year_legend(fig_or_ax, years, colors, labels, **kwargs):
    handles = [plt.Line2D([], [], linestyle='none', marker='o', markersize=8, markerfacecolor=colors[y],
                          markeredgecolor=SURFACE) for y in years]
    fig_or_ax.legend(handles, [labels[y] for y in years], frameon=False, ncol=len(years), **kwargs)


def plot_dumbbells(nodata, out_dir, labels):
    years = sorted(nodata['year'].unique())
    colors = year_colors(years)
    thresholds = ordered_thresholds(nodata['threshold'])
    thr_labels = dict(zip(nodata['threshold'], nodata['threshold_label']))
    regions = sorted(nodata['region'].unique())
    height = 0.42 * len(thresholds) + 1.6

    for region in regions:
        fig, ax = plt.subplots(figsize=(7, height))
        draw_dumbbell(ax, nodata[nodata['region'] == region], thresholds, thr_labels, years, colors, True)
        ax.set_xlabel("Valid pixel ratio (share of pixels not NoData)")
        ax.set_title(f"{region_name(region)}: valid pixel ratio by strategy", loc='left', pad=26, fontsize=12)
        year_legend(ax, years, colors, labels, loc='lower left', bbox_to_anchor=(0, 1.0), borderaxespad=0.2)
        save(fig, out_dir, f"valid_ratio_dumbbell_{region}")

    fig, axes = plt.subplots(1, len(regions), figsize=(4.2 * len(regions) + 1.2, height), sharey=True, squeeze=False)
    for k, (ax, region) in enumerate(zip(axes[0], regions)):
        draw_dumbbell(ax, nodata[nodata['region'] == region], thresholds, thr_labels, years, colors, k == 0)
        ax.set_title(region_name(region), loc='left', fontsize=11)
    fig.supxlabel("Valid pixel ratio (share of pixels not NoData)", fontsize=10, color=INK_2)
    fig.suptitle("Valid pixel ratio by strategy", x=0.01, ha='left', fontsize=13, y=1.04)
    year_legend(fig, years, colors, labels, loc='lower left', bbox_to_anchor=(0.01, 0.94))
    save(fig, out_dir, "valid_ratio_dumbbell_all_regions")


# ----------------------------------------------------------------- heatmap ----

def class_columns(nodata):
    return [c.replace('pixels_', '', 1) for c in nodata.columns if c.startswith('pixels_')]


def region_classes(df_region, classes, base, min_share):
    """Classes that reach min_share of the valid area somewhere, largest base share first."""
    keep = [c for c in classes if df_region[f'ratio_of_valid_{c}'].max() >= min_share]
    base_rows = df_region[df_region['threshold'] == base]
    return sorted(keep, key=lambda c: -base_rows[f'ratio_of_valid_{c}'].mean())


def retention_table(df_region, year, thresholds, classes, base):
    d = df_region[df_region['year'] == year].set_index('threshold')
    table = pd.DataFrame(np.nan, index=classes, columns=thresholds)
    if base not in d.index:
        return table
    for cls in classes:
        base_px = d.at[base, f'pixels_{cls}']
        if base_px > 0:
            for thr in thresholds:
                if thr in d.index:
                    table.at[cls, thr] = d.at[thr, f'pixels_{cls}'] / base_px
    return table


def share_table(df_region, year, thresholds, rows, basis):
    """Class share per strategy: of all pixels (basis 'total') or of the valid pixels (basis 'valid')."""
    d = df_region[df_region['year'] == year].set_index('threshold')
    table = pd.DataFrame(np.nan, index=rows, columns=thresholds)
    for thr in thresholds:
        if thr not in d.index:
            continue
        for r in rows:
            table.at[r, thr] = d.at[thr, 'nodata_ratio'] if r == NODATA else d.at[thr, f'ratio_of_{basis}_{r}']
    return table


def cell_text(value, fmt):
    """Value in %: '0' only for a true zero; non-zero values that would round to zero in scientific notation."""
    pct = value * 100
    if pct == 0:
        return "0"
    text = fmt.format(pct)
    if float(text) == 0:
        mantissa, exponent = f"{pct:.1e}".split("e")
        return f"{mantissa}e{int(exponent)}"
    return text


def draw_heatmap(ax, table, thr_labels, cmap, ylabels, xlabels, vmax=1.0, fmt="{:.0f}", fontsize=8,
                 muted=None, texts=None, norm=None):
    """
    muted: optional boolean array; those cells get a neutral fill and muted text (e.g. too few samples).
    texts: optional array of strings replacing the default percent labels (e.g. counts).
    norm: optional matplotlib norm (e.g. TwoSlopeNorm for diverging values) replacing the 0..vmax scale.
    """
    data = table.to_numpy(dtype=float)
    if norm is not None:
        image = ax.imshow(np.ma.masked_invalid(data), cmap=cmap, norm=norm, aspect='auto')
    else:
        image = ax.imshow(np.ma.masked_invalid(np.clip(data, 0, vmax)), cmap=cmap, vmin=0, vmax=vmax, aspect='auto')
    for (i, j), value in np.ndenumerate(data):
        is_muted = muted is not None and bool(muted[i, j])
        if is_muted:
            # zorder 1: above the image, below the 2px gap gridlines (zorder 1.5)
            ax.add_patch(plt.Rectangle((j - 0.5, i - 0.5), 1, 1, facecolor=MUTED_FILL, edgecolor='none', zorder=1))
        if texts is not None:
            text = texts[i][j]
        else:
            text = "–" if np.isnan(value) else cell_text(value, fmt)
        if np.isnan(value) or is_muted:
            color = MUTED
        elif norm is not None:
            # diverging: white text only on the dark ends of the scale
            color = "white" if abs(float(norm(value)) - 0.5) > 0.3 else INK
        else:
            color = "white" if min(value, vmax) / vmax > 0.5 else INK
        ax.text(j, i, text, ha='center', va='center', fontsize=fontsize, color=color, zorder=2)

    n_rows, n_cols = data.shape
    # 2px surface gaps between cells (interior boundaries only, so the outer edge stays clean)
    ax.set_xticks(np.arange(0.5, n_cols - 1), minor=True)
    ax.set_yticks(np.arange(0.5, n_rows - 1), minor=True)
    ax.grid(which='minor', color=SURFACE, linewidth=2)
    ax.tick_params(which='minor', length=0)
    ax.set_xticks(range(n_cols), [thr_labels[t] for t in table.columns], rotation=35, ha='right')
    ax.set_yticks(range(n_rows), table.index)
    style_axes(ax)
    ax.tick_params(labelleft=ylabels, labelbottom=xlabels)
    return image


def plot_heatmap_figures(per_region, years, labels, thr_labels, out_dir, name, title, cbar_label,
                         vmax=None, fmt="{:.0f}", fontsize=8, note=None):
    """One figure per region (a panel per year) and one with all regions (rows) x years (columns)."""
    regions = list(per_region)
    cmap = LinearSegmentedColormap.from_list("heat", SEQUENTIAL_BLUE)
    cmap.set_bad(SURFACE)

    def scale(tables):
        return vmax if vmax is not None else max(float(np.nanmax(t.to_numpy(dtype=float))) for t in tables)

    def add_colorbar(fig, image, axes, fraction):
        cbar = fig.colorbar(image, ax=axes, fraction=fraction, pad=0.02)
        cbar.set_label(cbar_label, color=INK_2)
        cbar.ax.yaxis.set_major_formatter(PercentFormatter(1.0))
        cbar.outline.set_visible(False)
        cbar.ax.tick_params(length=0)

    def add_note(fig):
        if note:
            fig.text(0.01, 0, note, fontsize=8, color=MUTED, ha='left', va='top')

    for region in regions:
        tables = per_region[region]
        top = scale(tables.values())
        fig, axes = plt.subplots(1, len(years), figsize=(5.2 * len(years) + 1.2, 0.42 * len(tables[years[0]]) + 2.4),
                                 sharey=True, squeeze=False, layout="constrained")
        for k, (ax, year) in enumerate(zip(axes[0], years)):
            image = draw_heatmap(ax, tables[year], thr_labels, cmap, k == 0, True, top, fmt, fontsize)
            ax.set_title(labels[year], loc='left', fontsize=11)
        add_colorbar(fig, image, axes[0].tolist(), 0.025)
        fig.suptitle(f"{region_name(region)}: {title}", x=0.01, ha='left', fontsize=12)
        add_note(fig)
        save(fig, out_dir, f"{name}_{region}")

    top = scale(t for tables in per_region.values() for t in tables.values())
    heights = [len(per_region[r][years[0]]) for r in regions]
    fig, axes = plt.subplots(len(regions), len(years), figsize=(5.2 * len(years) + 1.8, 0.4 * sum(heights) + 3.2),
                             gridspec_kw={'height_ratios': heights}, squeeze=False, layout="constrained")
    for i, region in enumerate(regions):
        for k, year in enumerate(years):
            ax = axes[i][k]
            image = draw_heatmap(ax, per_region[region][year], thr_labels, cmap, k == 0, i == len(regions) - 1,
                                 top, fmt, fontsize)
            if i == 0:
                ax.set_title(labels[year], loc='left', fontsize=11)
            if k == 0:
                ax.set_ylabel(region_name(region), fontsize=11, color=INK, labelpad=10)
    fig.align_ylabels(axes[:, 0])
    fig.get_layout_engine().set(hspace=0.05)
    add_colorbar(fig, image, axes.ravel().tolist(), 0.02)
    fig.suptitle(title[0].upper() + title[1:], x=0.01, ha='left', fontsize=13)
    add_note(fig)
    save(fig, out_dir, f"{name}_all_regions")


def text_color_on(hex_color):
    """Primary ink on light fills, white on dark fills (relative luminance)."""
    rgb = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return INK if 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2] > 0.3 else "white"


def segment_color(segment):
    return NODATA_COLOR if segment == NODATA else CLASS_COLORS.get(segment, MUTED)


def stack_order(rows):
    """Palette classes in palette order, then any class without a fixed colour, then NoData."""
    unknown = sorted(r for r in rows if r not in CLASS_COLORS and r != NODATA)
    return [c for c in CLASS_COLORS if c in rows] + unknown + ([NODATA] if NODATA in rows else [])


def draw_share_bars(ax, table, thr_labels, ylabels, xlabels):
    rows = np.arange(len(table.columns))
    left = np.zeros(len(rows))
    for segment in stack_order(table.index):
        widths = table.loc[segment].fillna(0).to_numpy(dtype=float)
        color = segment_color(segment)
        ax.barh(rows, widths, left=left, height=0.68, color=color, edgecolor=SURFACE, linewidth=1.5)
        for i, (width, start) in enumerate(zip(widths, left)):
            if width >= 0.1:  # label only segments wide enough to hold the text
                ax.text(start + width / 2, i, f"{width * 100:.2f}", ha='center', va='center', fontsize=7,
                        color=text_color_on(color))
        left += widths
    ax.set_yticks(rows, [thr_labels[t] for t in table.columns])
    ax.set_ylim(len(rows) - 0.5, -0.5)
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(PercentFormatter(1.0))
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axes(ax)
    ax.tick_params(labelleft=ylabels, labelbottom=xlabels)


def segment_legend(fig, segments, note=None):
    handles = [plt.Rectangle((0, 0), 1, 1, color=segment_color(s)) for s in segments]
    # One column on the right, top-to-bottom in stacking order (left-to-right in the bars).
    fig.legend(handles, segments, loc='outside right upper', ncol=1, frameon=False, handlelength=1.2, fontsize=9)
    if note:
        fig.text(0.01, 0, note, fontsize=8, color=MUTED, ha='left', va='top')


def plot_share_bars(per_region, years, labels, thr_labels, out_dir, name, title, xlabel, note=None):
    """Stacked class shares per strategy: one figure per region, one with all regions."""
    regions = list(per_region)
    n_thr = len(next(iter(per_region.values()))[years[0]].columns)

    for region in regions:
        tables = per_region[region]
        fig, axes = plt.subplots(1, len(years), figsize=(5.2 * len(years) + 1.2, 0.42 * n_thr + 2.6),
                                 sharey=True, squeeze=False, layout="constrained")
        for k, (ax, year) in enumerate(zip(axes[0], years)):
            draw_share_bars(ax, tables[year], thr_labels, k == 0, True)
            ax.set_title(labels[year], loc='left', fontsize=11)
            ax.set_xlabel(xlabel)
        fig.suptitle(f"{region_name(region)}: {title}", x=0.01, ha='left', fontsize=12)
        segment_legend(fig, stack_order(tables[years[0]].index), note)
        save(fig, out_dir, f"{name}_{region}")

    fig, axes = plt.subplots(len(regions), len(years), figsize=(5.2 * len(years) + 1.2, (0.34 * n_thr + 0.6) * len(regions) + 1.6),
                             sharex=True, squeeze=False, layout="constrained")
    for i, region in enumerate(regions):
        for k, year in enumerate(years):
            ax = axes[i][k]
            draw_share_bars(ax, per_region[region][year], thr_labels, k == 0, i == len(regions) - 1)
            if i == 0:
                ax.set_title(labels[year], loc='left', fontsize=11)
            if k == 0:
                ax.set_ylabel(region_name(region), fontsize=11, color=INK, labelpad=10)
            if i == len(regions) - 1:
                ax.set_xlabel(xlabel)
    fig.align_ylabels(axes[:, 0])
    fig.suptitle(title[0].upper() + title[1:], x=0.01, ha='left', fontsize=13)
    all_rows = {r for tables in per_region.values() for r in tables[years[0]].index}
    segment_legend(fig, stack_order(all_rows), note)
    save(fig, out_dir, f"{name}_all_regions")


def plot_class_figures(nodata, out_dir, labels, base, min_share):
    years = sorted(nodata['year'].unique())
    thresholds = ordered_thresholds(nodata['threshold'])
    thr_labels = dict(zip(nodata['threshold'], nodata['threshold_label']))
    classes = class_columns(nodata)
    regions = sorted(nodata['region'].unique())
    base_ok = base in set(nodata['threshold'])
    if not base_ok:
        print(f"Base strategy '{base}' not in the data; skipping class retention heatmaps.")

    kept, retention = {}, {}
    for region in regions:
        df_region = nodata[nodata['region'] == region]
        kept[region] = region_classes(df_region, classes, base, min_share)
        if base_ok:
            retention[region] = {y: retention_table(df_region, y, thresholds, kept[region], base) for y in years}

    if base_ok:
        base_label = thr_labels[base]
        plot_heatmap_figures(
            retention, years, labels, thr_labels, out_dir, "class_retention_heatmap",
            f"class pixels kept by each strategy, relative to {base_label}",
            f"Class pixels kept (% of {base_label})", vmax=1.0,
            note=f"Values above 100 mean the strategy labels more pixels of the class than {base_label}; "
                 f"colour is capped at 100. {SMALL_VALUE_NOTE}")

    bases = {
        'total': ("class share of all pixels (NoData included)", "Share of all pixels (%)"),
        'valid': ("class composition of the valid (mapped) pixels", "Share of valid pixels (%)"),
    }
    note = "Classes without any pixels in the region are not shown."
    heatmap_note = f"{note} {SMALL_VALUE_NOTE}"
    for basis, (title, axis_label) in bases.items():
        shares = {}
        for region in regions:
            df_region = nodata[nodata['region'] == region]
            # Every class that occurs in the region, largest share under the base strategy first.
            present = region_classes(df_region, [c for c in classes if df_region[f'pixels_{c}'].max() > 0],
                                     base, 0.0)
            rows = present + ([NODATA] if basis == 'total' else [])
            shares[region] = {y: share_table(df_region, y, thresholds, rows, basis) for y in years}
        plot_heatmap_figures(shares, years, labels, thr_labels, out_dir, f"class_share_heatmap_{basis}",
                             title, axis_label, fmt="{:.2f}", fontsize=7, note=heatmap_note)
        plot_share_bars(shares, years, labels, thr_labels, out_dir, f"class_share_bars_{basis}", title, axis_label,
                        note)


def plot_all(in_dir, out_dir=None, base=BASE_THRESHOLD, min_share=0.01):
    in_dir = Path(in_dir)
    out_dir = Path(out_dir) if out_dir else in_dir / "figures"
    nodata_csv = in_dir / "compiled_molcopa_nodata_summary.csv"
    if not nodata_csv.exists():
        print(f"{nodata_csv} not found; no valid ratio figures generated.")
        return
    out_dir.mkdir(parents=True, exist_ok=True)

    nodata = pd.read_csv(nodata_csv)
    areas_csv = in_dir / "compiled_molcopa_class_areas.csv"
    areas = pd.read_csv(areas_csv) if areas_csv.exists() else None
    labels = year_labels(sorted(nodata['year'].unique()), areas)

    with plt.rc_context(RC):
        plot_dumbbells(nodata, out_dir, labels)
        plot_class_figures(nodata, out_dir, labels, base, min_share)


def main():
    parser = argparse.ArgumentParser(description="Plot MOLCOPA valid pixel ratio figures (PNG + SVG).")
    parser.add_argument("--in_dir", required=True, help="Output directory of aggregate_molcopa_results.py.")
    parser.add_argument("--out_dir", default=None, help="Directory for the figures. Defaults to <in_dir>/figures.")
    parser.add_argument("--base_threshold", default=BASE_THRESHOLD,
                        help="Strategy used as the 100%% reference in the class retention heatmaps.")
    parser.add_argument("--min_class_share", type=float, default=0.01,
                        help="Class retention heatmaps only: show a class if it reaches this share of the valid "
                             "area for some strategy/year. The class share figures always show every class.")
    args = parser.parse_args()
    plot_all(args.in_dir, args.out_dir, args.base_threshold, args.min_class_share)


if __name__ == "__main__":
    main()
