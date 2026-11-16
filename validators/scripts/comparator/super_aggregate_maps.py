#!/usr/bin/env python3
"""
super_aggregate_maps.py
=======================
Aggregates multiple Folium HTML maps into a single interactive dashboard
with a sidebar menu for switching between regions and years.
"""

import os
import re
import argparse
from pathlib import Path
import json
import base64

# --- HTML Template ---
DASHBOARD_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MOLCX Benchmark Map Dashboard</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600&display=swap" rel="stylesheet">
    <style>
        :root {
            --sidebar-width: 320px;
            --primary-color: #2563eb;
            --bg-dark: #f8fafc;
            --bg-sidebar: #ffffff;
            --text-main: #0f172a;
            --text-muted: #64748b;
            --border-color: #e2e8f0;
            --hover-bg: #f1f5f9;
            --active-bg: #2563eb;
        }

        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }

        body {
            font-family: 'Inter', sans-serif;
            background-color: var(--bg-dark);
            color: var(--text-main);
            display: flex;
            height: 100vh;
            overflow: hidden;
        }

        /* Sidebar */
        aside {
            width: var(--sidebar-width);
            background-color: var(--bg-sidebar);
            border-right: 1px solid var(--border-color);
            display: flex;
            flex-direction: column;
            flex-shrink: 0;
            transition: all 0.3s ease;
        }

        .sidebar-header {
            padding: 24px;
            border-bottom: 1px solid var(--border-color);
        }

        .sidebar-header h1 {
            font-size: 1.25rem;
            font-weight: 600;
            letter-spacing: -0.025em;
            margin-bottom: 4px;
        }

        .sidebar-header p {
            font-size: 0.875rem;
            color: var(--text-muted);
        }

        .search-container {
            padding: 16px 24px;
        }

        .search-input {
            width: 100%;
            padding: 10px 14px;
            background: #f8fafc;
            border: 1px solid var(--border-color);
            border-radius: 8px;
            color: var(--text-main);
            font-size: 0.875rem;
            outline: none;
            transition: all 0.2s;
        }

        .search-input:focus {
            background: #ffffff;
            border-color: var(--primary-color);
            box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.1);
        }

        .map-list {
            flex: 1;
            overflow-y: auto;
            padding: 12px;
        }

        .map-item {
            padding: 12px 16px;
            border-radius: 8px;
            cursor: pointer;
            margin-bottom: 4px;
            transition: all 0.2s;
            display: flex;
            flex-direction: column;
            gap: 4px;
        }

        .map-item:hover {
            background-color: var(--hover-bg);
        }

        .map-item.active {
            background-color: var(--active-bg);
            color: #ffffff;
            box-shadow: 0 4px 12px rgba(37, 99, 235, 0.2);
        }

        .map-item .region {
            font-weight: 600;
            font-size: 0.9375rem;
        }

        .map-item .year {
            font-size: 0.65rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            padding: 2px 8px;
            border-radius: 20px;
            background: #f1f5f9;
            color: var(--text-muted);
        }

        .map-item .year.static {
            background: #dcfce7;
            color: #15803d;
            border: 1px solid #bbf7d0;
        }

        .map-item .year.historical {
            background: #fef3c7;
            color: #b45309;
            border: 1px solid #fde68a;
        }

        .map-item .path {
            font-size: 0.7rem;
            color: var(--text-muted);
            word-break: break-all;
            opacity: 0.6;
            font-family: 'JetBrains Mono', 'Fira Code', monospace;
            margin-top: 6px;
            display: block;
            line-height: 1.4;
        }

        .map-info {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 4px;
        }
        
        .map-item.active .region {
            color: #ffffff;
        }

        .map-item.active .year {
            background: rgba(255, 255, 255, 0.2);
            color: #ffffff;
            border-color: rgba(255, 255, 255, 0.3);
        }

        .map-item.active .year.static {
            background: rgba(255, 255, 255, 0.2);
            color: #ffffff;
            border-color: rgba(255, 255, 255, 0.3);
        }

        .map-item.active .year.historical {
            background: rgba(255, 255, 255, 0.2);
            color: #ffffff;
            border-color: rgba(255, 255, 255, 0.3);
        }

        .map-item.active .path {
            color: rgba(255, 255, 255, 0.7);
            opacity: 0.9;
        }

        /* Main Content */
        main {
            flex: 1;
            position: relative;
            background: #f8fafc;
            display: flex;
            flex-direction: column;
        }

        .main-header {
            padding: 16px 24px;
            background-color: var(--bg-sidebar);
            border-bottom: 1px solid var(--border-color);
            display: flex;
            align-items: center;
            justify-content: space-between;
            z-index: 10;
        }

        .main-header h2 {
            font-size: 1.1rem;
            font-weight: 600;
        }

        .main-header .badge-container {
            display: flex;
            gap: 8px;
            align-items: center;
        }

        .main-header .full-path {
            font-size: 0.75rem;
            color: var(--text-muted);
            font-family: monospace;
            background: #f1f5f9;
            padding: 4px 8px;
            border-radius: 4px;
            border: 1px solid #e2e8f0;
        }

        iframe {
            flex: 1;
            width: 100%;
            height: 100%;
            border: none;
            display: block;
        }

        .empty-state {
            position: absolute;
            top: 50%;
            left: 50%;
            transform: translate(-50%, -50%);
            text-align: center;
            color: var(--text-muted);
        }

        .loader {
            display: none;
            position: absolute;
            top: 24px;
            right: 24px;
            width: 24px;
            height: 24px;
            border: 3px solid rgba(0, 0, 0, 0.05);
            border-top: 3px solid var(--primary-color);
            border-radius: 50%;
            animation: spin 1s linear infinite;
        }

        @keyframes spin { 0% { transform: rotate(0deg); } 100% { transform: rotate(360deg); } }

        /* Scrollbar */
        ::-webkit-scrollbar { width: 6px; }
        ::-webkit-scrollbar-track { background: transparent; }
        ::-webkit-scrollbar-thumb { background: #cbd5e1; border-radius: 10px; }
        ::-webkit-scrollbar-thumb:hover { background: #94a3b8; }
    </style>
</head>
<body>
    <aside>
        <div class="sidebar-header">
            <h1>MOLCX Maps</h1>
            <p id="map-count">Loading maps...</p>
        </div>
        <div class="search-container">
            <input type="text" class="search-input" placeholder="Search region or year..." id="searchBox">
        </div>
        <div class="map-list" id="mapList">
            <!-- Map items will be injected here -->
        </div>
    </aside>

    <main>
        <div class="main-header" id="mainHeader" style="display: none;">
            <h2 id="currentRegion">Region Name</h2>
            <div class="badge-container">
                <span id="currentYear" class="year">2019</span>
                <span id="currentPath" class="full-path">path/to/file.html</span>
            </div>
        </div>
        <div class="loader" id="loader"></div>
        <div class="empty-state" id="emptyState">
            <h2>No Map Selected</h2>
            <p>Select a region from the sidebar to view benchmark results.</p>
        </div>
        <iframe id="mapFrame" src="about:blank"></iframe>
    </main>

    <script>
        const maps = __MAPS_DATA__;
        const listContainer = document.getElementById('mapList');
        const frame = document.getElementById('mapFrame');
        const emptyState = document.getElementById('emptyState');
        const loader = document.getElementById('loader');
        const searchBox = document.getElementById('searchBox');
        const mapCountEl = document.getElementById('map-count');
        const mainHeader = document.getElementById('mainHeader');
        const currentRegionEl = document.getElementById('currentRegion');
        const currentYearEl = document.getElementById('currentYear');
        const currentPathEl = document.getElementById('currentPath');

        let currentActive = null;

        function renderList(filter = '') {
            listContainer.innerHTML = '';
            const filtered = maps.filter(m => 
                m.region.toLowerCase().includes(filter.toLowerCase()) || 
                m.year.toString().includes(filter) ||
                m.path.toLowerCase().includes(filter.toLowerCase())
            );

            mapCountEl.textContent = `${filtered.length} regions+years found`;

            filtered.forEach((map, index) => {
                const item = document.createElement('div');
                item.className = 'map-item';
                if (currentActive === map.id) item.classList.add('active');
                
                const isStatic = map.year.toString() === '2019';
                const yearType = isStatic ? 'Static' : 'Historic';
                const yearClass = isStatic ? 'year static' : 'year historical';
                
                item.innerHTML = `
                    <div class="map-info">
                        <span class="region">${map.region}</span>
                        
                        <span class="${yearClass}" title="${map.year}">${yearType} (${map.year})</span>
                    </div>
                    <span class="path">${map.path}</span>
                `;
                
                item.onclick = () => loadMap(map.id);
                listContainer.appendChild(item);
            });
        }

        function loadMap(id) {
            const map = maps.find(m => m.id === id);
            if (!map) return;

            currentActive = id;
            emptyState.style.display = 'none';
            mainHeader.style.display = 'flex';
            loader.style.display = 'block';

            // Update Header
            currentRegionEl.textContent = map.region;
            currentYearEl.textContent = map.year.toString() === '2019' ? 'Static (2019)' : `Historical (${map.year})`;
            currentYearEl.className = map.year.toString() === '2019' ? 'year static' : 'year historical';
            currentPathEl.textContent = map.path;
            
            // Set active class in list
            document.querySelectorAll('.map-item').forEach(el => {
                const isMatch = el.querySelector('.region').textContent === map.region && 
                               el.querySelector('.year').getAttribute('title') === map.year.toString();
                el.classList.toggle('active', isMatch);
            });

            // Set iframe src to the relative path
            frame.src = map.path;
            
            frame.onload = () => {
                loader.style.display = 'none';
            };
        }

        searchBox.oninput = (e) => renderList(e.target.value);

        // Initial render
        renderList();
        
        // Auto-load first map if available
        if (maps.length > 0) {
            setTimeout(() => loadMap(maps[0].id), 100);
        }
    </script>
</body>
</html>
"""

def parse_product(path):
    """Product of a map: the folder after <Historic|Static>_products_processing (e.g. MOLCA, MOLCOPA), or None."""
    parts = Path(path).parts
    for i, part in enumerate(parts[:-1]):
        if part.endswith("_products_processing"):
            return parts[i + 1]
    return None


def parse_metadata(path):
    """
    Extracts Region and Year from a path like:
    .../RegionName_Year_UTM/Comparison/<comparison set, e.g. benchmark_tiles>/aggregated_results/benchmark_map.html
    """
    parts = path.parts
    folder_name = "Unknown"
    try:
        # Find 'Comparison' and look at the folder before it
        idx = parts.index("Comparison")
        folder_name = parts[idx-1]
    except (ValueError, IndexError):
        # Fallback to scanning parent directories
        for p in path.parents:
            if "_UTM" in p.name:
                folder_name = p.name
                break
    
    match = re.search(r'^(.*)_(\d{4})_UTM$', folder_name)
    if match:
        return match.group(1).replace("_", " "), match.group(2)
    
    # Generic fallback
    year_match = re.search(r'(\d{4})', folder_name)
    year = year_match.group(1) if year_match else "N/A"
    region = folder_name.replace(year, "").replace("_UTM", "").replace("_", " ").strip()
    if not region: region = "Unnamed Region"
    return region, year

def main():
    parser = argparse.ArgumentParser(description="Aggregate distributed Folium maps into a single dashboard.")
    parser.add_argument("--base_dirs", type=str, nargs='+', required=True, help="Base directory or directories to scan for benchmark_map.html files.")
    parser.add_argument("--output", type=str, default="aggregated_dashboard.html", help="Path to the output dashboard HTML.")
    parser.add_argument("--comparison_set", type=str, default=None,
                        help="Only maps of <Region>_<Year>_UTM/Comparison/<comparison_set>/aggregated_results "
                             "(e.g. benchmark_tiles, cci_ph2_cycle2). Default: every set.")
    args = parser.parse_args()

    base_paths = [Path(b).resolve() for b in args.base_dirs]
    output_path = Path(args.output).resolve()
    
    map_files = []
    for base_path in base_paths:
        if not base_path.exists():
            print(f"Error: Directory {base_path} does not exist.")
            continue
        print(f"Scanning for maps in: {base_path}...")
        for root, _, files in os.walk(base_path):
            for file in files:
                # <set>/aggregated_results/benchmark_map.html: keep one comparison set only
                if file == "benchmark_map.html" and (not args.comparison_set
                                                     or Path(root).parent.name == args.comparison_set):
                    map_files.append(Path(root) / file)
    
    map_files.sort()
    
    if not map_files:
        print("No 'benchmark_map.html' files found.")
        return

    print(f"Found {len(map_files)} maps. Calculating relative paths...")

    maps_data = []
    for i, path in enumerate(map_files):
        region, year = parse_metadata(path)
        product = parse_product(path)
        if product and len({parse_product(p) for p in map_files}) > 1:
            # several products (e.g. MOLCA and MOLCOPA) of the same region / year: tell them apart
            region = f"{region} \u00b7 {product}"
        
        # Calculate relative path from dashboard output location to the map file
        try:
            rel_path = os.path.relpath(path, output_path.parent)
        except ValueError:
            # Fallback to absolute path if on different drives (Windows)
            rel_path = str(path)
            
        print(f"  [{i+1}/{len(map_files)}] Found: {region} ({year}) -> {rel_path}")
        
        maps_data.append({
            "id": i,
            "region": region,
            "year": year,
            "path": rel_path
        })

    # Create the final HTML
    output_html = DASHBOARD_TEMPLATE.replace("__MAPS_DATA__", json.dumps(maps_data))
    
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(output_html)

    print(f"\n\x1b[32m\u2705 Dashboard generated successfully: {output_path}\x1b[0m")
    print(f"Total size: {os.path.getsize(output_path) / 1024:.2f} KB (using links)")

if __name__ == "__main__":
    main()
