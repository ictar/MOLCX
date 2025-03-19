
PREPROCESSING_REGISTRY = {}
def register_preprocessing_step(name):
    """注册预处理操作"""
    def decorator(func):
        PREPROCESSING_REGISTRY[name] = func
        print(f'Register preprocessor {name}')
        return func
    return decorator