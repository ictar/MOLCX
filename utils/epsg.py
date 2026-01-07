

def get_epsg_from_tileid(tile_id):
    """
    Parse the S2 Tile ID (e.g., '50SMG') and return the corresponding UTM EPSG code.
    """
    if tile_id.startswith("T"):
        tile_id = tile_id[1:]
        
    # Extract UTM Zone (first two characters)
    zone = int(tile_id[:2])

    # Extract latitude band (third character)
    lat_band = tile_id[2].upper()
    
    # MGRS rules: N to X is northern hemisphere, C to M is southern hemisphere
    # (excluding I and O, which are not used in MGRS)
    if 'N' <= lat_band <= 'X':
        # Northern hemisphere: 326 + Zone
        base = 32600
        hemisphere = "North"
    else:
        # Southern hemisphere: 327 + Zone
        base = 32700
        hemisphere = "South"
        
    epsg_code = base + zone
    #print(f"Tile {tile_id}: Zone {zone} {hemisphere} -> EPSG:{epsg_code}")
    return str(epsg_code)