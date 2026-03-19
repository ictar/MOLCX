# Validators 改进计划 & TODO

本文档详细描述了对 `validators` 模块进行代码审查后发现的潜在风险及改进建议。

## 1. 路径匹配风险优化
- **问题文件**: `validators/error_matrix.py`
- **具体细节**: `sum_error_matrix` 函数中使用 `glob.glob(f"{em_dir}*.csv")`。如果 `em_dir` 结尾缺少分隔符，会导致路径匹配异常或匹配到错误文件。
- **推荐操作**: 
    - [x] 使用 `os.path.join(em_dir, "*.csv")` 替代字符串拼接。
    - [ ] 在函数入口处增加对 `em_dir` 是否存在的检查。

## 2. 硬编码命名规则解耦
- **问题文件**: `validators/stats.py`, `validators/indices.py`, `validators/error_matrix.py`
- **具体细节**: 许多地方使用 `name.split('_')[1]` 或硬编码的字符串索引（如 `split("-")[7]`）来提取 Tile ID (TID)。这导致代码对文件命名规范高度敏感。
- **推荐操作**: 
    - [ ] 提取统一的 `get_tid_from_path` 工具函数，并支持配置正则匹配模式。
    - [ ] 允许通过命令行参数显式传递 TID 匹配正则表达式。

## 3. 数值转换稳定性增强
- **问题文件**: `validators/error_matrix.py`
- **具体细节**: 在 `error_matrix_raw` 中，采样值在转换前直接调用 `.astype(int)`。如果栅格包含 `NaN`（即便处理了 `nodata` 也可能因重投影产生），会导致转换崩溃。
- **推荐操作**: 
    - [ ] 在 `astype(int)` 转换前，显式检查并处理 `NaN` 或 `Inf` 值。
    - [ ] 考虑在采样后立即使用 `np.nan_to_num` 或 `dropna`。

## 4. 标签过滤鲁棒性
- **问题文件**: `validators/evaluate_molcopa_threshold.py`
- **具体细节**: 过滤 NoData 标签时使用了 `if "No data" not in ele['Label']`。这种硬编码的大小写敏感匹配极易漏掉 "NO DATA" 或 "no data"。
- **推荐操作**: 
    - [ ] 使用 `.upper()` 或正则忽略大小写进行匹配：`if "NO DATA" not in ele['Label'].upper()`。
    - [ ] 优先基于 `Class code` 常量进行过滤，而非字符串 Label。

## 5. 采样效率优化
- **问题文件**: `validators/comparator.py`
- **具体细节**: `compare_rasters_on_common_points` 函数在循环内部逐个点调用 `src.sample([coord])`。对于成千上万个点的验证，这种同步 I/O 效率极低。
- **推荐操作**: 
    - [ ] 将所有坐标一次性传递给 `src.sample(coords)`。
    - [ ] 使用 `rasterio` 的 `multiband sample` 特性进一步提速。

## 6. 硬编码并发控制
- **问题文件**: `validators/evaluate_molcopa_threshold.py`
- **具体细节**: `max_workers = 2` 被硬编码在代码中，无法充分利用高性能服务器的多核性能。
- **推荐操作**: 
    - [ ] 将 `max_workers` 作为命令行参数暴露出来。
    - [ ] 默认值改为 `os.cpu_count() - 1` 或类似动态逻辑。

## 7. NoData 逻辑统一
- **问题文件**: `validators/error_matrix.py`
- **具体细节**: 在 GRASS 环境下的 `error_matrix` 中使用 `0.00000001` 填充缺失类（Reindex）。这虽然避免了除零，但不如标准的 Mask 机制清晰。
- **推荐操作**: 
    - [ ] 统一使用标准的 0 填充，并在计算指标时使用 `np.divide(..., where=condition)`。

---
*创建日期: 2026-03-19*  
*状态: 待处理 (Pending)*
