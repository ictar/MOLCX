
# from coordinates range to bounding box
def coordinate_range_to_bounding_box(lat_range, lon_range):
    """
    Parse latitude and longitude ranges in the format "0N-18.5N, 18W-43.5E" 
    and convert them into decimal degrees.

    Args:
    - lat_range (str): Latitude range in format "min_lat-max_lat".
    - lon_range (str): Longitude range in format "min_lon-max_lon".

    Returns:
    - (tuple): Tuple of (min_lat, max_lat, min_lon, max_lon) as floats.
    """
    # Parse latitudes (N -> positive, S -> negative)
    min_lat_str, max_lat_str = lat_range.split('-')
    min_lat = float(min_lat_str[:-1]) * (-1 if min_lat_str[-1] == 'S' else 1)
    max_lat = float(max_lat_str[:-1]) * (-1 if max_lat_str[-1] == 'S' else 1)
    
    # Parse longitudes (W -> negative, E -> positive)
    min_lon_str, max_lon_str = lon_range.split('-')
    min_lon = float(min_lon_str[:-1]) * (-1 if min_lon_str[-1] == 'W' else 1)
    max_lon = float(max_lon_str[:-1]) * (-1 if max_lon_str[-1] == 'W' else 1)
    
    return [[
        [min_lon, min_lat],  # Bottom-left
        [min_lon, max_lat],  # Top-left
        [max_lon, max_lat],  # Top-right
        [max_lon, min_lat],  # Bottom-right
        [min_lon, min_lat]   # Closing the polygon
    ]]

