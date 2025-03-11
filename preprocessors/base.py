from abc import ABC, abstractmethod

class BasePreprocessor(ABC):
    """预处理基类"""

    @abstractmethod
    def preprocess(self, dataset):
        pass
