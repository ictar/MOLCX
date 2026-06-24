# Pre-Matching 工作流设计讨论

> **状态**: 讨论阶段，未实现  
> **创建日期**: 2026-05-14  
> **最后更新**: 2026-05-14（结合用户反馈修订）  
> **背景**: 在正式进行 MOLCA/MOLCOPA 生成之前，引入一个 **预匹配** 步骤，以数据驱动的方式辅助 legend harmonization（图例协调）到 MOLCX 目标图例。

> **已确认决策**  
> 1. Phase 1 无需改代码，直接在配置文件中不写 `reclassify` 步骤即可；  
> 2. Phase 3 纯人工，工具只输出统计报告，不做任何自动化写规则；  
> 3. 锚点数据集为**可选参数**，有则做锚定共现分析，无则做纯两两共现分析；  
> 4. 全流程使用 **GRASS** 环境（与现有 MOLCA 流程一致）。

---

## 1. 问题背景与动机

### 当前流程
目前每个 dataset 的预处理流程末尾包含一个 `reclassify` 步骤（见 `preprocessors/reclassify.py`），
该步骤通过预先编写好的规则文件（`rec_rules/*.txt`）将各数据集的原始图例重分类为统一的 MOLCX 目标图例（如 `Forest`, `Cropland`, `Urban` 等）。

```
原始数据 → [merge/clip/...] → [reclassify to MOLCX legend] → MOLCA/MOLCOPA 生成
```

**问题**：`reclassify` 规则文件目前**手动维护**。对于新数据集或图例体系不熟悉的数据集，这些规则难以制定，且容易出错。

### 预匹配的动机
在没有先验知识的情况下，我们希望：

1. 在 **保留原始图例** 的情况下，先通过空间重叠关系"看一看"不同数据集之间类别的共现情况；
2. 利用这份**统计分析结果**作为参考依据，**人工制定** legend harmonization 规则；
3. 最终再用这些规则重跑正式的 MOLCA 流程。

这与已有的 `matcher/legend_matcher/` 中基于共现矩阵的图例匹配逻辑 (`lm_cooccurrence_matrix.py`) 思路相同。当提供锚点数据集时，以其已知的 MOLCX 映射作为参考；不提供锚点时，退化为纯两两共现矩阵分析。

---

## 2. 预匹配流程设计（三阶段）

```
Phase 1: 预处理（不含 reclassify）
    ↓
Phase 2: 跨产品统计生成（类似 r.cross，输出组合次数/频率）
    ↓
Phase 3: 基于统计结果做 legend harmonization
```

### Phase 1 — 预处理，配置文件中不写 reclassify 步骤

**目标**：让每个数据集保留自身的原始类别编码/标签，只做空间对齐（clip、merge、reprojection 等）。

**实现方式（零代码改动）**：

预处理步骤已通过配置文件（`preprocessors` 字典）按数据集名指定。正式 MOLCA 流程的配置中，末尾会包含 `reclassify` 步骤。预匹配时，只需使用一份**不包含 `reclassify` 的配置**即可：

```python
# 正式 MOLCA 流程的 preprocessors 配置（参考）
preprocessors = {
    'default': ['merge', 'clip', 'reclassify'],  # 含 reclassify
    'SomeDataset': ['merge', 'threshold', 'clip', 'reclassify'],
}

# 预匹配阶段的 preprocessors 配置（不含 reclassify）
preprocessors_pre_matching = {
    'default': ['merge', 'clip'],               # 不含 reclassify
    'SomeDataset': ['merge', 'threshold', 'clip'],
}
```

**关键点**：`generator.py` 中的 `_serial` / `_parallel_*` 函数通过 `pattern = region+"*"+tile_id+"_M_R"` 搜索 reclassify 后的 raster。预匹配阶段需将搜索 pattern 改为 `*_M`（即不带 `_R` 后缀）。这是 `generator.py` 中唯一需要调整的地方，或者通过新建 `pre_matching_generator()` 函数（传入不同的 pattern）来实现，而无需修改 `preprocessors/` 下的任何代码。

**输出物**：每个 tile 中，每个 dataset 对应一张 GRASS raster，保留**原始类别编码**，命名如：
```
{region}_{year}_{ed_unique}_{tile_id}_M
```

---

### Phase 2 — 跨产品统计（Pre-MOLCA 统计生成器）

**目标**：类比 `molca.py` 中的 `r.cross` + `r.category` 逻辑，但不生成最终的 MOLCA 地图，而是生成**每种组合（combination）的像素数量和频率**。

#### 2.1 核心数据结构

对于一个 tile，假设有 N 个数据集（保留原始图例），`r.cross` 生成的每一行代表一种像素组合，例如：

```
Combination ID | DS_A_class | DS_B_class | DS_C_class | pixel_count | frequency(%)
-----------------------------------------------------------------------------
1              | Forest     | Closed_Tree| Tree_Cover | 12045       | 8.3%
2              | Cropland   | Agriculture| Farmland   | 9821        | 6.7%
3              | Forest     | NULL       | Tree_Cover | 3201        | 2.2%
...
```

#### 2.2 输出文件设计

每个 tile 输出一个或多个 CSV 文件，存放在 `stat_dir/pre_matching/`:

| 文件 | 内容 |
|---|---|
| `{tid}_raw_combinations.csv` | 完整组合表，包含每个数据集的原始类别标签、像素数、占比 |
| `{tid}_pairwise_cocm_{DSa}_{DSb}.csv` | 两两数据集之间的共现矩阵（行=DSa类，列=DSb类，值=像素数） |
| `{tid}_pairwise_cocm_{DSa}_{DSb}_norm.csv` | 归一化版本（按行归一化 = DSa某类有多少%落在DSb各类中） |

跨 tile 汇总（在所有 tile 处理完后）：

| 文件 | 内容 |
|---|---|
| `global_combinations_count.csv` | 所有 tile 汇总后的组合出现次数（按组合种类聚合） |
| `global_pairwise_cocm_{DSa}_{DSb}.csv` | 全局两两共现矩阵 |

#### 2.3 与现有代码的关系

现有 `molca.py` 中的 `molca_generation_v2()` 函数内已经有部分统计逻辑（`nodata_stats_*`），但这些统计是在 reclassify **之后** 做的，以 MOLCX 目标类为单位。

预匹配阶段需要在 reclassify **之前**做，以**各数据集自身的原始类别**为单位。

可以考虑新建一个函数 `pre_matching_stats_generation(tid, dss_raw, region, **kws)`，其逻辑如下：

```python
# 伪代码
def pre_matching_stats_generation(tid, dss_raw, region, **kws):
    """
    dss_raw: 每个数据集保留原始图例的 GRASS raster 名列表
    """
    # 1. r.cross 生成组合
    run_command("r.cross", input=dss_raw, output=cp_name, overwrite=True)
    
    # 2. r.category 读取每个组合的类别标签
    cp_combinations = parse_command("r.category", map=cp_name, separator="; ")
    
    # 3. r.stats 获取每个组合的像素数
    cp_stats = parse_command("r.stats", input=cp_name, flags='cn')
    
    # 4. 合并，生成 raw_combinations.csv
    # 5. 两两组合 → pairwise co-occurrence matrix
    # 6. 存储到 stat_dir/pre_matching/
```

---

### Phase 3 — 基于统计结果的 Legend Harmonization（纯人工）

**决策：Phase 3 完全人工，工具不做任何自动化。**

这一阶段是**分析和决策层**。工具只输出统计报告（Phase 2 的产出），由人工基于这些报告来制定 reclassify 规则。

#### 3.1 人工工作流

1. 查看 `{tid}_raw_combinations.csv` — 了解各数据集类别的实际共现组合；
2. 查看 `global_pairwise_cocm_{DSa}_{DSb}_norm.csv`（归一化矩阵）— 判断 DSa 的某类对应 DSb 的哪个类概率最高；
3. 若指定了锚点数据集（已有 MOLCX 规则的数据集），重点查看 **待映射数据集 × 锚点数据集** 的归一化共现矩阵行向量；
4. 根据分析结果，手动编写 `preprocessors/rec_rules/{DSname}.txt`。

#### 3.2 典型分析场景

通过观察共现统计，可以发现以下信号（供人工判断参考）：

| 信号 | 含义 |
|---|---|
| 某类在所有数据集中都是 NULL | 可能是本地特有类，或覆盖范围不重叠 |
| 某类的行向量高度集中在一列 | 强映射关系，对应规则置信度高 |
| 某类的行向量分散在多列 | 混合类或定义模糊，需人工决定合并/拆分 |
| 两数据集之间大量频率为 0 | 覆盖范围不重叠或系统性分类差异 |

#### 3.3 最终产出（由人工生成）

```
preprocessors/rec_rules/
└── {DSname}.txt    # 人工编写的 GRASS r.reclass 规则文件
```

---

## 3. 与现有模块的关系及改动范围

| 模块 | 改动类型 | 说明 |
|---|---|---|
| `preprocessors/` | **不改动** | 现有预处理步骤保持不变；只需在调用时传入不含 `reclassify` 的配置 |
| `molcx/generator.py` | 新增入口函数 | 新增 `pre_matching_generator()`，仅改变搜索 pattern（`_M` 代替 `_M_R`）和 map_generator |
| `molcx/` | 新增文件 | 新建 `pre_matching.py`，内含 `pre_matching_stats_generation()` 函数，类比 `molca.py` |
| `matcher/legend_matcher/` | 复用 | 复用 `normalize_co_occurrence_matrix()` 做归一化输出 |
| `usecases/` | 新增脚本 | 新增 `run_pre_matching.py` 作为命令行入口，接受可选的 `--anchor_ds` 参数 |
| 规则文件 `rec_rules/` | 不改动 | 现有规则文件保持不变；预匹配阶段不使用它们 |

---

## 4. 关键设计决策（已确认）

### ✅ Q1: 工具链选择 → GRASS
使用 `r.cross` + `r.category` + `r.stats`，与现有 MOLCA 流程完全一致，在 GRASS 环境中运行。

### ✅ Q2: 统计粒度 → tile 级别 + 全局汇总
- 每个 tile 单独输出 `{tid}_raw_combinations.csv` 和两两共现矩阵；
- 所有 tile 处理完成后，汇总生成 `global_pairwise_cocm_*.csv`。

### ✅ Q3: 锚点数据集 → 可选参数
锚点数据集（`anchor_ds`）作为**可选参数**传入：

| 场景 | 行为 |
|---|---|
| 提供 `anchor_ds`（如 CCI，已有 MOLCX 规则） | 在共现矩阵输出中，单独高亮 **待映射数据集 × 锚点** 的共现关系，便于人工对照 |
| 不提供 `anchor_ds` | 做纯两两共现矩阵分析，输出所有数据集对的共现矩阵 |

```python
# run_pre_matching.py 命令行示例
python run_pre_matching.py \
    --matcher_csv path/to/matcher.csv \
    --stat_dir path/to/output/ \
    --anchor_ds CCI_LC    # 可选；不传则做纯两两分析
```

### ✅ Q4: Phase 3 自动化程度 → 纯人工
工具只输出统计报告，人工基于报告编写 `rec_rules/*.txt`。不做自动化。

---

## 5. 与现有 legend_matcher 的区别

| 维度 | `legend_matcher/lm_cooccurrence_matrix.py` | 本方案（Pre-Matching） |
|---|---|---|
| **输入** | 多组独立 tif 文件（无 GRASS 依赖） | GRASS 预处理后的 raster（空间对齐完毕） |
| **参考锚点** | 两两数据集对等匹配 | 以 MOLCX 目标类体系为锚点 |
| **输出目标** | 任意两数据集之间的图例匹配 | 各数据集到 MOLCX 目标类的映射规则 |
| **触发时机** | 独立分析阶段 | 嵌入 MOLCA 预处理流程内（在 reclassify 之前） |
| **与 MOLCA 关系** | 独立工具，用于探索性分析 | MOLCA 流程的前置步骤，产出物直接用于生成规则 |

---

## 6. 建议实现顺序（未来参考）

> 本节仅作记录，不代表当前要实现的内容。Phase 3 不需要实现，由人工完成。

1. **Step 1** — 新建 `molcx/pre_matching.py`，实现 `pre_matching_stats_generation(tid, dss_raw, region, **kws)`：
   - 调用 `r.cross` + `r.category` + `r.stats`；
   - 生成 `{tid}_raw_combinations.csv` 和两两共现矩阵（原始 + 归一化）；
   - 若传入 `anchor_ds`，单独输出 **待映射数据集 × 锚点** 的矩阵。
2. **Step 2** — 在 `molcx/generator.py` 中新建 `pre_matching_generator()`，参照现有 `molcx_generator()` 框架，但：
   - 搜索 GRASS raster 的 pattern 改为 `*_M`（不带 `_R`）；
   - 将 `map_generator` 替换为 `pre_matching_stats_generation`。
3. **Step 3** — 新建 `usecases/run_pre_matching.py`，提供命令行入口：
   - 参数：`--matcher_csv`, `--stat_dir`, `--anchor_ds`（可选）, `--only_tiles`（可选）等；
   - 调用 `pre_matching_generator()`；
   - 运行结束后，汇总所有 tile 的共现矩阵为全局版本。

---

*创建日期: 2026-05-14*  
*状态: 讨论阶段 (Discussion Only)*
