import importlib
import pkgutil

# Make PREPROCESSING_REGISTRY accessible from decorator.py
from preprocessors.decorator import PREPROCESSING_REGISTRY  

# This automatically imports all Python modules in the preprocessors directory (excluding __init__.py and decorator.py)
for _, module_name, _ in pkgutil.iter_modules(__path__):
    if module_name not in ["decorator"]:  
        importlib.import_module(f"{__name__}.{module_name}")  
