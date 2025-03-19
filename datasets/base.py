import glob
import pandas as pd
from abc import ABC, abstractmethod

class BaseDataset(ABC):
    """Base class for all datasets"""

    def __init__(self, dataset_path, legend_path, null_value=None):
        self.dataset_path = dataset_path
        self.files = self._find_tif_files() if self.dataset_path else []
        self.data = []  # save data
        self.metadata = []  # extra information
        self.legends = self.load_legends(legend_path) # legend information
        self.crss = [] # CRS information 
        self.grasslayers = []
        self.merge_grasslayer = None
        self.rec_merge_grasslayer = None
        self.null_value = null_value

    def _find_tif_files(self):
        """Find all tiff files"""
        return glob.glob(f"{self.dataset_path}/*.tif")
        
    def set_files(self, files):
        """Set tif files"""
        self.files = files
        
    def load_legends(self, legend_path):
        return pd.read_csv(legend_path)
    
    @abstractmethod
    def parse_tif_name(self):
        """parse tif name"""
        pass
    
    @abstractmethod
    def load_data(self):
        """load data"""
        pass

    def get_summary(self, mode='base'):
        """get statistics of the data"""
        summary = {"num_files": len(self.files)}
        
        return summary
    
    def get_crs(self):
        if len(self.crss) >= 1:
            return self.crss[0]
        return None
    
    def get_null_value(self):
        return self.null_value

    @abstractmethod
    def save_data(self, output_path):
        """save data"""
        pass
