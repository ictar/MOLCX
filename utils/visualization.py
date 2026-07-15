import os
import rasterio
import numpy as np
import pandas as pd
from pathlib import Path
from rasterio.plot import show
from matplotlib import pyplot
from matplotlib.patches import Patch

def vis_raster_class_dist(rpath, code_labels, save_to):
    raster_name = Path(rpath).stem
    with rasterio.open(rpath) as src:
        data = src.read(1)
        uniq_counts = np.unique(data, return_counts=True, equal_nan=True)
        print(uniq_counts)
        df = pd.DataFrame(uniq_counts).T
        df = df.rename(columns={0: 'Class_Code', 1: 'Pixel_Count'})
        df['Class_Label'] = df['Class_Code'].apply(lambda x: code_labels.get(x, x))
        # add Class_Label
        # plot
        fig, (axi, axh) = pyplot.subplots(1,2, figsize=(14,7))
        show(src, ax=axi, title=f'MOLCA Map (name={raster_name})')
        #show_hist((src, 1), bins=20, ax=axh)
        df.plot.bar(x='Class_Label', y='Pixel_Count', legend=False,  ax=axh)
        # 在柱状图顶部标注数值
        axh.bar_label(axh.containers[0], fmt='%d', fontsize=12, label_type='edge')
        ipath = os.path.join(save_to, f'{raster_name}_class_distribution.png')
        pyplot.savefig(ipath)
        print('Distrubtion image is saved to ', ipath)
        
        


def plot_classified_map(data, src, ax, title, code2label=None, code2color=None, plot_legend=True, legend_kwargs=None):
    """
    将单波段分类栅格数据绘制为彩色地图，并自动添加图例。
    
    Args:
        data (np.ndarray): 2D 整数数组 (H, W)。
        src (object): 用于获取 extent 的元数据对象 (如 src.bounds)。
        ax (matplotlib.axes.Axes): 绘图的目标子图。
        title (str): 标题。
        code2label (dict): {code: label_string}，用于生成图例。
        code2color (dict): {code: (R, G, B, A)}，用于上色和生成图例。
        plot_legend (bool): 是否绘制图例。
        legend_kwargs (dict): 传递给 ax.legend() 的额外参数 (如位置 loc, bbox_to_anchor)。
    """
    
    # 1. Color Mapping
    if code2color is None:
        ax.imshow(data, cmap='tab20', interpolation='nearest')
        ax.set_title(title)
        return
    
    # process code2color in case it is a hex string dict, convert to RGBA tuples
    for code, color in code2color.items():
        if isinstance(color, str):
            # Convert hex to RGBA
            color = color.lstrip('#')
            lv = len(color)
            if lv == 6: # RGB
                r, g, b = tuple(int(color[i:i+2], 16) for i in (0, 2, 4))
                a = 255
            elif lv == 8: # RGBA
                r, g, b, a = tuple(int(color[i:i+2], 16) for i in (0, 2, 4, 6))
            else:
                raise ValueError(f"Invalid color format for code {code}: {color}")
            code2color[code] = (r, g, b, a)

    # 构建调色板 (Lookup Table)
    # 过滤无效的 code (NaN 或非数字)
    valid_color_codes = [c for c in code2color.keys() if np.isscalar(c) and np.isfinite(c)]
    
    if not valid_color_codes:
        # 如果没有有效的颜色定义，退回到默认显示
        ax.imshow(data, cmap='tab20', interpolation='nearest')
        ax.set_title(title)
        return

    # 找出最大 ID
    data_max = np.nanmax(data) if data.size > 0 else 0
    max_code = int(max(data_max, max(valid_color_codes)))
    
    # 构建 (Max+1, 4) 的数组
    palette = np.zeros((max_code + 1, 4), dtype=np.float32)
    
    # 填充调色板并归一化颜色 (0-255 -> 0.0-1.0)
    for code, color_tuple in code2color.items():
        if np.isscalar(code) and np.isfinite(code):
            palette[int(code)] = np.array(color_tuple) / 255.0

    # 处理数据中的 NaN 并映射到调色板
    # 将 NaN 暂时替换为 0 (或其他安全值)，或者我们可以保留 NaN 处理
    # 如果 data 本身是整数类型，不会有 NaN
    if np.issubdtype(data.dtype, np.floating):
        work_data = np.nan_to_num(data, nan=0).astype(int)
    else:
        work_data = data.astype(int)

    # Using the palette to create a colored image (H, W, 4)
    # Ensure work_data is within bounds [0, max_code]
    work_data = np.clip(work_data, 0, max_code)
    colored_image = palette[work_data]

    # 2. 处理空间范围 (Extent)
    extent = None
    if src is not None:
        try:
            # 尝试获取 bounds，兼容 rasterio src 对象或 profile 字典
            bounds = src.bounds if hasattr(src, 'bounds') else src.get('bounds')
            if bounds:
                extent = [bounds.left, bounds.right, bounds.bottom, bounds.top]
            else:
                # 如果 bounds 没有，尝试从 transform/width/height 计算
                transform = src.get('transform') if isinstance(src, dict) else getattr(src, 'transform', None)
                width = src.get('width') if isinstance(src, dict) else getattr(src, 'width', None)
                height = src.get('height') if isinstance(src, dict) else getattr(src, 'height', None)
                if transform and width and height:
                    xs = [transform.c, transform.c + transform.a * width, transform.c + transform.b * height, transform.c + transform.a * width + transform.b * height]
                    ys = [transform.f, transform.f + transform.d * width, transform.f + transform.e * height, transform.f + transform.d * width + transform.e * height]
                    left, right = min(xs), max(xs)
                    bottom, top = min(ys), max(ys)
                    extent = [left, right, bottom, top]
        except:
            pass # Use default extent if bounds are not available

    # 3. Plot image
    ax.imshow(colored_image, extent=extent, interpolation='nearest')
    ax.tick_params(axis='y', labelrotation=90)
    ax.set_title(title)
    
    # 4. 生成并添加图例 (Legend) - 修复部分
    if plot_legend and code2label:
        legend_patches = []
        
        # 仅为同时存在于 label 和 color 定义中的类别创建图例
        # (通常我们希望显示所有定义的类别，即使地图中当前没有这个类)
        for code, label in code2label.items():
            if code in code2color:
                # 获取归一化颜色
                norm_color = np.array(code2color[code]) / 255.0
                patch = Patch(facecolor=norm_color, label=label, edgecolor='black', linewidth=0.5)
                legend_patches.append(patch)
        
        # 设置默认图例参数
        default_legend_kwargs = {
            'loc': 'lower right',
            'fontsize': 8,
            'framealpha': 0.8,
            'title': 'Legend'
        }
        
        # 如果用户传了参数，覆盖默认值
        if legend_kwargs:
            default_legend_kwargs.update(legend_kwargs)
            
        if legend_patches:
            ax.legend(handles=legend_patches, **default_legend_kwargs)


def plot_tile_metric_distribution(gdf, column, title, out_path):
    """
    plot choropleth map of tile-level metric and overlay contextily basemap.
    
    Args:
        gdf (geopandas.GeoDataFrame): geo-dataframe containing tile geometry boundaries (EPSG:4326) and metric data.
        column (str): metric column name to be plotted.
        title (str): image title.
        out_path (str/Path): image save path.
    """
    import contextily as ctx
    from matplotlib import pyplot as plt
    
    # convert to Web Mercator projection (EPSG:3857) to match contextily basemap
    gdf_3857 = gdf.to_crs(epsg=3857)
    
    fig, ax = plt.subplots(figsize=(12, 10))
    
    # select colormap according to the feature of the column
    cmap = "viridis"
    if "nodata" in column.lower():
        cmap = "OrRd"
    elif "valid" in column.lower():
        cmap = "YlGn"
        
    gdf_3857.plot(
        column=column,
        cmap=cmap,
        legend=True,
        legend_kwds={'label': title, 'orientation': 'vertical'},
        alpha=0.75,
        edgecolor='black',
        linewidth=0.5,
        ax=ax
    )
    
    # add basemap
    try:
        ctx.add_basemap(ax, source=ctx.providers.Esri.WorldImagery)
    except Exception as e:
        print(f"Warning: failed to add basemap for {column}: {e}")
        
    ax.set_title(title, fontsize=14, fontweight='bold', pad=15)
    ax.axis('off')
    
    plt.tight_layout()
    plt.savefig(out_path, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"Saved distribution plot to {out_path}")