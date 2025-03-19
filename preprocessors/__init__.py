import importlib
import pkgutil

# 确保 PREPROCESSING_REGISTRY 可以从 decorator.py 访问
from preprocessors.decorator import PREPROCESSING_REGISTRY  

# 自动导入 preprocessors 目录下的所有 Python 模块（排除 __init__.py 和 decorator.py）
for _, module_name, _ in pkgutil.iter_modules(__path__):
    if module_name not in ["decorator"]:  
        importlib.import_module(f"{__name__}.{module_name}")  
