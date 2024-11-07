from grass.script import run_command, parse_command, read_command
import pandas as pd
from os.path import exists

def ClfMap_N_pixels(map_ptrn, stat_save_to, summary_save_to):
    """calculate cell counts for each class of all classified tiles for one specific location. It can be used for any classified maps, including HRLC and MOLCA. Ref: CINECA_processing_and_data\MOA_stored\MOA_N_pixels.py

    Args:
        map_ptrn (str): pattern of map name, used to seach maps in GRASS DB
        stat_save_to (str): path of the final static file, per tile
        summary_save_to (str): path of the final static file, summary
    """    
    maps = list(parse_command("g.list", type="raster", pattern=map_ptrn).keys())
    
    stat_df = pd.DataFrame()
    if exists(stat_save_to):
        stat_df = pd.read_csv(stat_save_to, index_col=0)
        
    for mp in maps:
        mid = mp.split("-")[7]
        if mid in stat_df:
            print(f"Skip {mid} because it has been handled before")
            continue
        
        mn = f"CP_{mid}_F_v2"
        run_command("g.region", raster=mp)
        map_counts =list(parse_command("r.stats", input=mn, flags='cl').keys())
        map_counts_df = pd.DataFrame(map_counts)
        map_counts_df = map_counts_df[0].str.replace("no data", "NoData")
        map_counts_df = map_counts_df.str.split(" ", expand=True)
        map_counts_df.columns = ['code', 'label', mid]
        map_counts_df[mid] = map_counts_df[mid].astype(int)
        map_counts_df = map_counts_df.set_index('label')
        map_counts_df = map_counts_df.drop(['code'], axis=1)
        map_counts_df = map_counts_df.T
        stat_df = pd.concat([stat_df,map_counts_df])
    
    stat_df.to_csv(stat_save_to)
    
    # summary
    sum_df = stat_df.sum()
    sum_df.to_csv(summary_save_to)
    
    # calculate the ratio of the valid value: Proportion of classified map valid values = sum of all the pixels in classified map classes / sum of all the pixels in classified map classes and NoData
    total = sum_df.sum()
    ratio = (total-sum_df["NoData"]) / total
    print(f"#TotalPixel={total}, RatioOfInvalidPixel={ratio:.4f}")
    