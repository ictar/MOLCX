from abc import ABC, abstractmethod

class BaseDataset(ABC):
    """所有数据集的基类"""

    def __init__(self, dataset_path):
        self.dataset_path = dataset_path
        self.data = None  # 存储数据
        self.metadata = None  # 可能需要存储额外信息

    @abstractmethod
    def load_data(self):
        """加载数据"""
        pass

    @abstractmethod
    def get_summary(self):
        """返回数据的统计信息"""
        pass

    @abstractmethod
    def save_data(self, output_path):
        """保存数据"""
        pass
