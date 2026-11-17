#!/usr/bin/env python3
"""
tile_metric_style.py
====================
One definition of how per-tile metrics are coloured, shared by
  - export_benchmark_to_gpkg.py: QGIS styles (QML) stored in the GeoPackage (layer_styles table), and
  - plot_tile_metric_map.py: the static tile maps,
so that QGIS and the figures use the same class breaks and colours.

Colours (values in [0, 1], e.g. OA, Kappa, F1): ColorBrewer Spectral (11 classes), red = low, yellow = middle,
blue = high, fixed breaks (0.05 wide from 0.5 to 1, everything below 0.5 in the dark red class) so that maps of
different comparisons are comparable. Differences (e.g. OA Mix - OA MOLCA): diverging red <-> blue around a grey "no difference" class.
"""

import re
import sqlite3
from xml.sax.saxutils import quoteattr

# ---------------------------------------------------------------------------------------------- names ----

REFERENCE_COMPARISON = "molca_esa_cci_ph2"  # the reference map of the difference styles / panels when present
METRIC_LABELS = {"Overall_Accuracy": "OA", "Kappa": "Kappa", "MCC": "MCC", "OA_area": "OA (area)",
                 "F1": "F1", "PA": "PA", "UA": "UA"}


def extra_comparison_name(comp_name: str) -> str:
    """molcx_MixOAMajor_3_067_esa_cci_ph2 -> molcx_MixOAMajor_3_067_only_esa_cci_ph2: the pixels that only the
    MOLCOPA map labels (not MOLCA)."""
    return re.sub(r'(_esa_cci_ph\d+)?$', r'_only\1', comp_name, count=1)


def is_extra_comparison(comp_name: str) -> bool:
    return re.search(r'_only(_esa_cci_ph\d+)?$', comp_name) is not None


def short_comp_name(comp_name: str) -> str:
    """compare_molcx_MixOAMajor_3_067_esa_cci_ph2 / molcx_MixOAMajor_3_067_esa_cci_ph2 -> Mix 0.67,
    molca_esa_cci_ph2 -> MOLCA, molcx_N-1_esa_cci_ph2 -> N-1, molcx_MixOAMajor_3_067_only_esa_cci_ph2 -> Mix 0.67 only."""
    name = comp_name.replace("compare_", "", 1)
    name = re.sub(r'_esa_cci_ph\d+$', '', name)
    if name.endswith("_only"):
        return short_comp_name(name[:-len("_only")]) + " only"
    if name.startswith("molcx_"):
        name = name[len("molcx_"):]
    if name == "molca":
        return "MOLCA"
    match = re.match(r'^(Majority|MixOAMajor)_\d+_(\d+)$', name)  # e.g. MixOAMajor_3_067 -> Mix 0.67
    if match:
        digits = match.group(2)
        threshold = float(f"{digits[0]}.{digits[1:]}") if len(digits) > 1 else float(digits)
        return f"{'Mix' if match.group(1) == 'MixOAMajor' else 'Maj'} {threshold:g}"
    return name


def order_comparisons(comparisons):
    """The reference comparison (MOLCA) first, then the others sorted."""
    comps = sorted(set(comparisons))
    if REFERENCE_COMPARISON in comps:
        comps.remove(REFERENCE_COMPARISON)
        comps.insert(0, REFERENCE_COMPARISON)
    return comps


# ------------------------------------------------------------------------------------- breaks/colours ----

TEXT_INK = "#1f1f1e"     # label text
HALO = "#ffffff"         # label halo and cell outline (surface gap between overlapping tiles)
NO_DATA = "#d9d9d6"

# ColorBrewer Spectral, low (red) -> high (blue) (11 classes: < 0.5, then 0.05 wide up to 1)
SEQ_COLORS = ["#9e0142", "#d53e4f", "#f46d43", "#fdae61", "#fee08b", "#ffffbf",
              "#e6f598", "#abdda4", "#66c2a5", "#3288bd", "#5e4fa2"]
SEQ_EDGES = [-1.0, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0]

# diverging: red arm (negative, the second map agrees less with CCI), grey midpoint, blue arm (positive)
DIV_COLORS = ["#b8302f", "#e34948", "#ef8a86", "#f7c4c1", "#f0efec", "#b7d3f6", "#6da7ec", "#2a78d6", "#104281"]
DIV_EDGES = [-1.0, -0.1, -0.05, -0.02, -0.005, 0.005, 0.02, 0.05, 0.1, 1.0]


def seq_labels():
    return ["< 0.50"] + [f"{lo:.2f} – {hi:.2f}" for lo, hi in zip(SEQ_EDGES[1:-1], SEQ_EDGES[2:])]


def div_labels():
    labels = []
    for lo, hi in zip(DIV_EDGES[:-1], DIV_EDGES[1:]):
        if lo == DIV_EDGES[0]:
            labels.append(f"< {hi:+.3g}")
        elif hi == DIV_EDGES[-1]:
            labels.append(f"> {lo:+.3g}")
        elif lo < 0 < hi:
            labels.append(f"± {hi:.3g} (no difference)")
        else:
            labels.append(f"{lo:+.3g} – {hi:+.3g}")
    return labels


# ---------------------------------------------------------------------------------------------- QML ----

def _rgba(hex_color, alpha=255):
    h = hex_color.lstrip("#")
    return f"{int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{alpha}"


def _fill_symbol(name, color):
    return f"""      <symbol alpha="0.85" clip_to_extent="1" force_rhr="0" name="{name}" type="fill">
        <layer class="SimpleFill" enabled="1" locked="0" pass="0">
          <Option type="Map">
            <Option name="color" type="QString" value="{_rgba(color)}"/>
            <Option name="outline_color" type="QString" value="{_rgba(HALO)}"/>
            <Option name="outline_style" type="QString" value="solid"/>
            <Option name="outline_width" type="QString" value="0.3"/>
            <Option name="outline_width_unit" type="QString" value="MM"/>
            <Option name="style" type="QString" value="solid"/>
          </Option>
        </layer>
      </symbol>
"""


def graduated_qml(value_expr, edges, colors, labels, label_expr, font_size=8):
    """QGIS style: graduated fill on value_expr (features whose value is NULL are not drawn) and labels with
    label_expr (NULL = no label), text with a white halo, placed over the polygon's centroid; labels that would
    collide are hidden (displayAll=0) and appear when zooming in."""
    ranges = "".join(
        f'      <range label={quoteattr(lab)} lower="{lo:.6f}" upper="{hi:.6f}" render="true" symbol="{i}"/>\n'
        for i, (lo, hi, lab) in enumerate(zip(edges[:-1], edges[1:], labels)))
    symbols = "".join(_fill_symbol(i, c) for i, c in enumerate(colors))
    return f"""<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.34" styleCategories="Symbology|Labeling" labelsEnabled="1">
  <renderer-v2 type="graduatedSymbol" attr={quoteattr(value_expr)} graduatedMethod="GraduatedColor" symbollevels="0" enableorderby="0" forceraster="0">
    <ranges>
{ranges}    </ranges>
    <symbols>
{symbols}    </symbols>
  </renderer-v2>
  <labeling type="simple">
    <settings calloutType="simple">
      <text-style fieldName={quoteattr(label_expr)} isExpression="1" fontFamily="Arial" fontSize="{font_size}" fontSizeUnit="Point" fontWeight="50" textColor="{_rgba(TEXT_INK)}" textOpacity="1" multilineHeight="1">
        <text-buffer bufferDraw="1" bufferSize="0.7" bufferSizeUnits="MM" bufferColor="{_rgba(HALO)}" bufferOpacity="0.9" bufferNoFill="1" bufferJoinStyle="128"/>
      </text-style>
      <text-format wrapChar="" multilineAlign="1"/>
      <placement placement="1" dist="0" distUnits="MM" centroidWhole="0" centroidInside="1" priority="5" offsetType="0" quadOffset="4" xOffset="0" yOffset="0" offsetUnits="MM"/>
      <rendering obstacle="0" displayAll="0" limitNumLabels="0" scaleVisibility="0" fontLimitPixelSize="0" upsidedownLabels="0" labelPerPart="0" mergeLines="0" drawLabels="1"/>
    </settings>
  </labeling>
</qgis>
"""


def _sql_str(s):
    return "'" + str(s).replace("'", "''") + "'"


def value_expr(column, filters=None):
    """'"column"' or 'CASE WHEN <filters> THEN "column" END' (filters: {field: value})."""
    col = f'"{column}"'
    if not filters:
        return col
    cond = " AND ".join(f'"{k}" = {_sql_str(v)}' for k, v in filters.items())
    return f"CASE WHEN {cond} THEN {col} END"


def number_label(expr, digits=2, signed=False):
    """Label expression: the value with `digits` decimals (with a + sign for differences), NULL -> no label."""
    if signed:
        return (f"CASE WHEN ({expr}) IS NOT NULL THEN (CASE WHEN ({expr}) > 0 THEN '+' ELSE '' END) "
                f"|| format_number({expr}, {digits}) END")
    return f"CASE WHEN ({expr}) IS NOT NULL THEN format_number({expr}, {digits}) END"


def metric_style(column, filters=None):
    expr = value_expr(column, filters)
    return graduated_qml(expr, SEQ_EDGES, SEQ_COLORS, seq_labels(), number_label(expr, 2))


def difference_style(column_a, column_b):
    """column_a - column_b (e.g. Mix - MOLCA), diverging."""
    expr = f'("{column_a}" - "{column_b}")'
    return graduated_qml(expr, DIV_EDGES, DIV_COLORS, div_labels(), number_label(expr, 3, signed=True))


# ------------------------------------------------------------------------------------- layer_styles ----

LAYER_STYLES_DDL = """
CREATE TABLE IF NOT EXISTS layer_styles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    f_table_catalog TEXT(256), f_table_schema TEXT(256), f_table_name TEXT(256), f_geometry_column TEXT(256),
    styleName TEXT(30), styleQML TEXT, styleSLD TEXT, useAsDefault BOOLEAN, description TEXT, owner TEXT(30),
    ui TEXT(30), update_time DATETIME DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))
"""


def write_layer_styles(gpkg_path, styles):
    """Stores QGIS styles in the GeoPackage (table layer_styles, as QGIS does), so that QGIS applies the default
    one when the layer is opened and lists the others under Layer Properties > Style.
    styles: [{'layer', 'name', 'qml', 'default' (bool), 'description'}]"""
    con = sqlite3.connect(str(gpkg_path))
    try:
        geom_cols = dict(con.execute("SELECT table_name, column_name FROM gpkg_geometry_columns").fetchall())
        con.execute(LAYER_STYLES_DDL)
        con.execute("INSERT OR IGNORE INTO gpkg_contents (table_name, data_type, identifier) "
                    "VALUES ('layer_styles', 'attributes', 'layer_styles')")
        for s in styles:
            con.execute("DELETE FROM layer_styles WHERE f_table_name = ? AND styleName = ?", (s['layer'], s['name']))
            con.execute(
                "INSERT INTO layer_styles (f_table_catalog, f_table_schema, f_table_name, f_geometry_column, "
                "styleName, styleQML, styleSLD, useAsDefault, description, owner, ui) "
                "VALUES ('', '', ?, ?, ?, ?, '', ?, ?, '', '')",
                (s['layer'], geom_cols.get(s['layer'], 'geom'), s['name'], s['qml'], int(bool(s.get('default'))),
                 s.get('description', '')))
        con.commit()
    finally:
        con.close()
