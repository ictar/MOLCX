#!/usr/bin/env python3
"""
plot_tile_metric_map.py
=======================
Static tile maps from the GeoPackage of export_benchmark_to_gpkg.py: one figure per region / year and metric,
one panel per map (MOLCA, MOLCOPA strategies) with every tile coloured by the metric and its value printed on the
cell, plus one difference panel per map against the reference (MOLCA when present: map - MOLCA).
When the GeoPackage has the extra pixels of a map ("<map> only", export_benchmark_to_gpkg.py), that panel
replaces the map's difference panel: MOLCA | Mix | Mix only.

Neighbouring MGRS tiles overlap (about 10 km on each side, more across UTM zone boundaries). To keep the map
readable every tile is drawn as the part of its footprint that is closer to its own centre than to any other
tile's centre (footprint clipped by the Voronoi cell of its centroid), so the cells form a mosaic without overlaps.
The panel size grows with the number of tiles across, so that the printed values stay readable.

Colours and class breaks are those of the QGIS styles stored in the GeoPackage (tile_metric_style.py):
Spectral (red = low, blue = high) for the metric, fixed breaks (0.05 from 0.5 to 1), diverging red <-> blue around a grey
"no difference" class for the differences.

Outputs in --out_dir, per region / year and metric:
  tile_map_<metric>_<Region>_<Year>.png   the figure
  tile_map_<metric>_<Region>_<Year>.csv   the plotted values (one row per tile: value per map and differences)

Usage
-----
python3 plot_tile_metric_map.py --gpkg benchmark_results.gpkg --out_dir tile_maps
python3 plot_tile_metric_map.py --gpkg benchmark_results.gpkg --metrics Overall_Accuracy Kappa --out_dir tile_maps
python3 plot_tile_metric_map.py --gpkg benchmark_results.gpkg --crs EPSG:4326 --out_dir tile_maps   # as in QGIS
"""

import argparse
import math
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import shapely  # noqa: E402
from shapely.ops import polylabel  # noqa: E402
from matplotlib.colors import BoundaryNorm, ListedColormap  # noqa: E402

from tile_cells import display_cells, local_crs  # noqa: E402
from tile_metric_style import (DIV_COLORS, DIV_EDGES, HALO, METRIC_LABELS, NO_DATA, SEQ_COLORS,  # noqa: E402
                               SEQ_EDGES, TEXT_INK, extra_comparison_name, is_extra_comparison,
                               order_comparisons,
                               short_comp_name)

AXIS_INK = "#6b6b68"
PANEL_MIN_IN, PANEL_MAX_IN = 4.2, 9.0   # panel width (inches)
CELL_IN = 0.36       # target cell width on paper (inches): room for "+0.05" at ~6 pt
MIN_FONT = 4.0       # values are not printed when the cells are too small for this size (pt)
MAX_LABELS = 1200    # tiles per panel above which values are not printed (unreadable)


def median_cell_width(tiles):
    b = tiles.geometry.bounds
    return float((b['maxx'] - b['minx']).median())


def label_size(cell_width_m, ax, fig, n_chars):
    """Font size (pt) that fits a value of n_chars characters (digits ~0.6 em wide) in the median cell."""
    x0, x1 = ax.get_xlim()
    ax_width_in = ax.get_position().width * fig.get_figwidth()
    cell_in = cell_width_m / (x1 - x0) * ax_width_in
    return max(0.0, min(9.0, cell_in * 72 * 0.75 / (0.6 * n_chars)))


def draw_panel(ax, fig, tiles, column, cmap, norm, title, fmt, n_chars, cell_width_m, show_labels):
    data = tiles[tiles[column].notna()]
    missing = tiles[tiles[column].isna()]
    if not missing.empty:
        missing.plot(ax=ax, color=NO_DATA, edgecolor=HALO, linewidth=0.4)
    data.plot(ax=ax, column=column, cmap=cmap, norm=norm, edgecolor=HALO, linewidth=0.5)
    ax.set_title(title, fontsize=10, loc="left", color=TEXT_INK)
    ax.set_axis_off()
    ax.set_aspect("equal")
    if not (show_labels and not data.empty):
        return 0
    size = label_size(cell_width_m, ax, fig, n_chars)
    if size < MIN_FONT:
        return len(data)
    # text box in map units, to skip the values that do not fit their cell (narrow cells at UTM zone seams)
    m_per_pt = (ax.get_xlim()[1] - ax.get_xlim()[0]) / (ax.get_position().width * fig.get_figwidth() * 72)
    skipped = 0
    for geom, value in zip(data.geometry, data[column]):
        p = polylabel(geom, tolerance=cell_width_m / 50)  # visual centre (pole of inaccessibility)
        # the largest of size, 85 %, 70 % of size whose text box (digits ~0.55 em, 10 % overhang allowed) fits
        fit = next((sz for sz in (size, size * 0.85, size * 0.7) if sz >= MIN_FONT and geom.contains(shapely.box(
            p.x - 0.5 * 0.9 * 0.55 * n_chars * sz * m_per_pt, p.y - 0.3 * sz * m_per_pt,
            p.x + 0.5 * 0.9 * 0.55 * n_chars * sz * m_per_pt, p.y + 0.3 * sz * m_per_pt))), None)
        if fit is None:
            skipped += 1
            continue
        # dark text on light cells, white text on dark cells
        r, g, b, _ = cmap(norm(value))
        ink = HALO if 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.45 else TEXT_INK
        ax.text(p.x, p.y, fmt(value), ha="center", va="center", fontsize=fit, color=ink)
    return skipped


def signed(v, digits=2):
    """+0.01 / -0.01, and 0.00 (not -0.00) for values that round to zero."""
    text = f"{v:+.{digits}f}"
    return text[1:] if float(text) == 0 else text


def nice_length_m(width_m, fraction=0.3):
    """Scale bar length: 1 / 2 / 5 x 10^k m closest below `fraction` of the map width."""
    target = width_m * fraction
    k = 10 ** math.floor(math.log10(target))
    return max(m * k for m in (1, 2, 5) if m * k <= target)


def add_scale_and_north(ax, minx, miny, maxx, maxy, strip, scale_bar=True):
    """Scale bar and, right of it, a small north arrow, in the empty strip below the tiles. The projection is
    centred on the tiles, so grid north = true north at the centre (with --crs: at the CRS's own centre).
    scale_bar=False (geographic CRS, degrees: the scale changes across the map): north arrow only."""
    width = maxx - minx
    x0 = minx + width * 0.02
    xa = x0
    if scale_bar:
        length = nice_length_m(width)
        y = miny - strip * 0.6
        h = strip * 0.1
        # two black / white halves, labels only at the ends
        for i in range(2):
            ax.add_patch(plt.Rectangle((x0 + i * length / 2, y), length / 2, h,
                                       facecolor=TEXT_INK if i == 0 else HALO, edgecolor=TEXT_INK, linewidth=0.6,
                                       clip_on=False, zorder=5))
        ax.text(x0, y + h * 2, "0", ha="center", va="bottom", fontsize=7, color=TEXT_INK, clip_on=False)
        ax.text(x0 + length, y + h * 2, f"{length / 1000:g} km", ha="center", va="bottom", fontsize=7,
                color=TEXT_INK, clip_on=False)
        xa = x0 + length + max(width * 0.08, length * 0.6)  # clear of the "<length> km" label
    # north arrow
    ya0, ya1 = miny - strip * 0.75, miny - strip * 0.2
    ax.annotate("", xy=(xa, ya1), xytext=(xa, ya0), clip_on=False, zorder=5,
                arrowprops=dict(arrowstyle="-|>,head_width=0.25,head_length=0.5", color=TEXT_INK, linewidth=1.0))
    ax.text(xa + width * 0.015, (ya0 + ya1) / 2, "N", ha="left", va="center", fontsize=8, fontweight="bold",
            color=TEXT_INK, clip_on=False)


def colorbar(fig, ax_list, cmap, norm, edges, label, ticks, tick_fmt=lambda v: f"{v:g}"):
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
    # equal width per class, so the open-ended outer classes (e.g. -1 to 0.5) do not dominate the bar
    cb = fig.colorbar(sm, ax=ax_list, orientation="horizontal", fraction=0.05, pad=0.03, aspect=40,
                      spacing="uniform")
    cb.set_ticks(ticks, labels=[tick_fmt(t) for t in ticks])
    cb.ax.tick_params(labelsize=7, color=AXIS_INK, labelcolor=TEXT_INK, length=2)
    cb.outline.set_linewidth(0.4)
    cb.outline.set_edgecolor(AXIS_INK)
    cb.set_label(label, fontsize=8, color=TEXT_INK)


def stem_name(group, metric):
    first = group.iloc[0]
    return f"tile_map_{metric}_{first['Region']}_{first['Year']}" if pd.notna(first['Region']) else f"tile_map_{metric}"


def plot_group(group, metric, out_dir, labels, crs=None):
    comps = order_comparisons(group['Comparison'].unique())
    ref = comps[0]
    wide = group.pivot_table(index='TileID', columns='Comparison', values=metric, aggfunc='first')
    geoms = group.drop_duplicates('TileID').set_index('TileID').geometry
    tiles = gpd.GeoDataFrame(wide.reindex(geoms.index), geometry=geoms.values, crs=group.crs)
    tiles = tiles.to_crs(crs or local_crs(tiles))
    geographic = tiles.crs.is_geographic  # e.g. EPSG:4326: degrees, no constant scale -> no scale bar
    tiles = tiles.set_geometry(display_cells(tiles.geometry))  # the GPKG has the real, overlapping footprints
    cell_w = median_cell_width(tiles)
    diff_cols = []
    # difference panel only for maps without a "<map> only" panel (which shows where the map differs from MOLCA)
    for comp in [c for c in comps[1:] if not is_extra_comparison(c) and extra_comparison_name(c) not in comps]:
        col = f"diff::{comp}"
        tiles[col] = tiles[comp] - tiles[ref]
        diff_cols.append((comp, col))

    n_seq, n_div = len(comps), len(diff_cols)
    n_panels = n_seq + n_div
    minx, miny, maxx, maxy = tiles.total_bounds
    strip = 0.1 * (maxy - miny)  # room below the tiles for the scale bar and north arrow
    aspect = (maxy - miny + strip) / max(maxx - minx, 1)
    # panel width: CELL_IN per tile across, within limits; height from the extent
    panel_w = min(max((maxx - minx) / max(cell_w, 1) * CELL_IN, PANEL_MIN_IN), PANEL_MAX_IN)
    panel_h = panel_w * min(max(aspect, 0.25), 1.6)
    fig, axes = plt.subplots(1, n_panels, figsize=(panel_w * n_panels, panel_h + 1.3), squeeze=False,
                             layout="constrained")
    axes = axes[0]
    show = labels and len(tiles) <= MAX_LABELS

    seq_cmap, seq_norm = ListedColormap(SEQ_COLORS), BoundaryNorm(SEQ_EDGES, len(SEQ_COLORS))
    div_cmap, div_norm = ListedColormap(DIV_COLORS), BoundaryNorm(DIV_EDGES, len(DIV_COLORS))
    m_label = METRIC_LABELS.get(metric, metric)
    titles = ([f"{m_label} · {short_comp_name(c)}" for c in comps] +
              [f"Δ{m_label} · {short_comp_name(c)} − {short_comp_name(ref)}" for c, _ in diff_cols])
    for ax, title in zip(axes, titles):
        ax.set_xlim(minx, maxx)
        ax.set_ylim(miny - strip, maxy)
        ax.set_aspect("equal")
        ax.set_axis_off()
        ax.set_title(title, fontsize=10, loc="left", color=TEXT_INK)

    # colour bars and title first: with the constrained layout they decide the final size of the panels
    colorbar(fig, list(axes[:n_seq]), seq_cmap, seq_norm, SEQ_EDGES, f"{m_label} (agreement with CCI HRLC)",
             SEQ_EDGES[1:-1:2])
    if n_div:
        colorbar(fig, list(axes[n_seq:]), div_cmap, div_norm, DIV_EDGES,
                 f"Δ{m_label} (> 0: agrees more with CCI than {short_comp_name(ref)})",
                 [DIV_EDGES[1], DIV_EDGES[3], DIV_EDGES[-4], DIV_EDGES[-2]], lambda v: f"{v:+g}")
    first = group.iloc[0]
    where = f"{first['Region']} {first['Year']}" if pd.notna(first['Region']) else "tiles"
    note = "" if show else f" (values not printed: {len(tiles)} tiles)" if labels else ""
    fig.suptitle(f"{where}: {m_label} per tile, {len(tiles)} tiles{note}", x=0.01, ha="left", fontsize=12,
                 color=TEXT_INK)
    fig.canvas.draw()  # final panel positions, needed for the label size

    skipped = 0
    for ax, comp, title in zip(axes[:n_seq], comps, titles):
        skipped += draw_panel(ax, fig, tiles, comp, seq_cmap, seq_norm, title, lambda v: f"{v:.2f}", 4, cell_w, show)
    for ax, (comp, col), title in zip(axes[n_seq:], diff_cols, titles[n_seq:]):
        skipped += draw_panel(ax, fig, tiles, col, div_cmap, div_norm, title, signed, 5, cell_w, show)
    if skipped:  # every value is in the CSV next to the figure
        fig.text(0.99, 0.005, f"{skipped} values not printed (cell too small); all values in "
                 f"{stem_name(group, metric)}.csv", ha="right", va="bottom", fontsize=7, color=AXIS_INK)
    for ax in axes:  # geopandas' plot resets the limits
        ax.set_xlim(minx, maxx)
        ax.set_ylim(miny - strip, maxy)
    add_scale_and_north(axes[0], minx, miny, maxx, maxy, strip, scale_bar=not geographic)  # same in every panel

    stem = stem_name(group, metric)
    out_png = out_dir / f"{stem}.png"
    fig.savefig(out_png, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    # the plotted values
    table = pd.DataFrame(tiles.drop(columns='geometry'))
    table.columns = [f"{metric}_{short_comp_name(c)}" if not c.startswith("diff::")
                     else f"d{metric}_{short_comp_name(c[6:])}_minus_{short_comp_name(ref)}" for c in table.columns]
    table.insert(0, "Region", first['Region'])
    table.insert(1, "Year", first['Year'])
    table.to_csv(out_dir / f"{stem}.csv")
    print(f"  {out_png.name}: {len(tiles)} tiles, maps {[short_comp_name(c) for c in comps]}")


def main():
    parser = argparse.ArgumentParser(description="Static tile maps of a per-tile metric (values printed on the cells).")
    parser.add_argument("--gpkg", required=True, help="GeoPackage of export_benchmark_to_gpkg.py")
    parser.add_argument("--metrics", nargs="+", default=["Overall_Accuracy"],
                        help="Columns of the all_results layer (default Overall_Accuracy; e.g. Kappa MCC OA_area)")
    parser.add_argument("--out_dir", required=True, help="Output folder")
    parser.add_argument("--crs", default=None,
                        help="CRS of the maps, e.g. EPSG:4326 (as the layers in QGIS: no scale bar) or a UTM zone "
                             "EPSG:32643 (default: Lambert azimuthal equal-area centred on the tiles, true shapes)")
    parser.add_argument("--no_labels", action="store_true", help="Do not print the values on the tiles")
    args = parser.parse_args()

    gdf = gpd.read_file(args.gpkg, layer="all_results")
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    missing = [m for m in args.metrics if m not in gdf.columns]
    if missing:
        print(f"[ERROR] not in all_results: {missing}; available: "
              f"{[c for c in gdf.columns if gdf[c].dtype.kind == 'f']}")
        sys.exit(1)
    keys = ['Processing', 'Region', 'Year']
    for metric in args.metrics:
        for _, group in gdf.groupby([gdf[k].fillna("") for k in keys], sort=True):
            plot_group(group, metric, out_dir, labels=not args.no_labels, crs=args.crs)
    print(f"Tile maps saved in {out_dir}")


if __name__ == "__main__":
    main()
