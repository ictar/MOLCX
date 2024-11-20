from grass_session import Session
import grass.script as gs
from functools import wraps

def grass_session(gisdb, location, mapset):
    """
    用于管理 GRASS session 的装饰器。函数执行前打开 session，执行后关闭。
    
    :param gisdb: GRASS 数据库路径。
    :param location: GRASS location 名称。
    :param mapset: GRASS mapset 名称。
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # 打开 GRASS session
            session = Session(gisdb=gisdb, location=location, mapset=mapset)
            session.open()
            try:
                # 执行被装饰的函数
                result = func(*args, **kwargs)
            finally:
                # 关闭 GRASS session
                session.close()
            return result
        return wrapper
    return decorator
