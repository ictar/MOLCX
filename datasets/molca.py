
class MOLCA:
    
    legend_dict = {5:'Shrubland', 7:'Grassland', 8:'Cropland', 13:'Built-up', 12:'Bareland', 16:'Permanent_ice_and_snow', 15:'Water', 9:'Wetland', 11:'Lichens_and_mosses', 2:'Evergreen needleleaf', 1:'Evergreen, broadleaf', 4:'Deciduous needle leaf', 3:'Deciduous broadleaf', 20: 'Forest'}
    
    @classmethod
    def get_classes_names(cls):
        return cls.legend_dict