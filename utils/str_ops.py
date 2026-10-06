
def divide_dss_multi_binary(dss, binary_ds_names):
     binaries, multis = [], []
     for dn in dss:
          is_binary = False
          for bn in binary_ds_names:
               if bn in dn:
                    is_binary = True
                    break
          if is_binary: binaries.append(dn)
          else: multis.append(dn)
     return binaries, multis

def get_class_ratio_col(cls_name: str) -> str:
     """Return standardized column name for class ratio (e.g. 'class_Lichens_and_Mosses_ratio')."""
     if cls_name in ("Lichens and mosses", "Lichens and Mosses"):
          return "class_Lichens_and_Mosses_ratio"
     return f"class_{cls_name.replace(' ', '_')}_ratio"

def get_class_count_col(cls_name: str) -> str:
     """Return standardized column name for class count (e.g. 'class_Built-up_count')."""
     if cls_name in ("Lichens and mosses", "Lichens and Mosses"):
          return "class_Lichens_and_Mosses_count"
     elif cls_name == "Built-up":
          return "class_Built-up_count"
     return f"class_{cls_name.replace(' ', '_')}_count"

def normalize_label_name(name) -> str:
     """Canonical form for matching class names: 'Lichens_and_Mosses', 'lichens and  mosses' -> 'lichens and mosses'."""
     return " ".join(str(name).replace("_", " ").replace("-", " ").split()).casefold()
