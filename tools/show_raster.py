import matplotlib.pyplot as plt
import rasterio
from rasterio.plot import show
import numpy as np
import matplotlib.colors as mcolors
import matplotlib.patches as mpatches
import xml.etree.ElementTree as ET

def read_qml_legend(qml_file):
    """
    解析 QML 文件，返回 code -> color 映射
    """
    tree = ET.parse(qml_file)
    root = tree.getroot()
    
    code2color = {}
    for symbol in root.findall(".//rasterrenderer/colorPalette/paletteEntry"):
        # 解析类别代码
        try:
            value = int(symbol.get("value"))
            code2color[value] = symbol.get("color")
        except Exception:
            continue
    return code2color

def plot_lulc_maps_qml(raster_dict, code2label, qml_file, ncols=2, figsize=(18,10), per_map_legend=True):
    plt.close('all')  # 防止重复
    code2color = read_qml_legend(qml_file)
    print('code2color:', code2color)
    
    names = list(raster_dict.keys())
    n_maps = len(names)
    nrows = int(np.ceil(n_maps / ncols))

    fig, axes = plt.subplots(nrows=nrows, ncols=ncols, figsize=figsize)
    axes = axes.flatten()

    for i, (name, raster_path) in enumerate(raster_dict.items()):
        ax = axes[i]
        with rasterio.open(raster_path) as src:
            data = src.read(1)
            mask = src.read_masks(1).astype(bool)
            unique_codes = sorted(np.unique(data[mask]))
            colors = [code2color.get(c, "#cccccc") for c in unique_codes]
            print(f"{name}: unique codes in data:", unique_codes, colors)
            cmap = mcolors.ListedColormap(colors)
            norm = mcolors.BoundaryNorm(unique_codes + [unique_codes[-1]+1], cmap.N)
            show(data, transform=src.transform, ax=ax, cmap=cmap, norm=norm)
            if per_map_legend:
                patches = [mpatches.Patch(color=code2color.get(c, "#cccccc"), label=code2label.get(c,str(c))) for c in unique_codes]
                ax.legend(handles=patches, loc='lower right', fontsize=8)
        ax.set_title(name)
        ax.axis("off")
    for j in range(i+1, len(axes)):
        fig.delaxes(axes[j])
    plt.tight_layout()
    plt.show()

# 类别标签
label2code = {'Shrubland':5, 'Grassland':7, 'Cropland':8, 'Built-up':13, 'Bareland':12, 'Permanent_ice_and_snow':16, 'Water':15, 'Wetland':9, 'Lichens_and_Mosses':11,'Forest':20, 'No data': 255}
code2label = {v:k for k,v in label2code.items()}

qml_file = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2/MOLCA_legend.qml"
# Example raster paths for different
raster_dict = {
    "MOLCA in Phase 1": r"c:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase 1\Map_Of_Land_Cover_Agreement_MOLCA\tifs\MOLCA_42WWD_v1.tif",
    "MOLCA with yearly DW": r"d:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Cycle1_processing\MOLCA_Siberia_2019\Results\Tiffs\MOLCA_42WWD_F.tif",
    "MOLCA without DW": r"d:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Cycle1_processing\MOLCA_Siberia_2019\Results_NoDW\Tiffs\MOLCA_42WWD_F.tif",
    "MOLCA with summer DW": r"d:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Cycle1_processing\MOLCA_Siberia_2019\Results_summerDW\Tiffs\MOLCA_42WWD_F.tif",
}

plot_lulc_maps_qml(raster_dict, code2label, qml_file)
