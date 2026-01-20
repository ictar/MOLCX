
PREPROCESSING_REGISTRY = {}
def register_preprocessing_step(name):
    """Register a preprocessing step.
    """
    def decorator(func):
        PREPROCESSING_REGISTRY[name] = func
        print(f'Register preprocessor {name}')
        return func
    return decorator