"""
Generic Massive ERA5 Collection Script.

=============================================================================
⚠️ [NO NEED TO MODIFY THIS CODE]
This script runs via the Terminal (Command Line). 
You pass the parameters when running it.

TERMINAL USAGE EXAMPLES:

1. Using a CSV file with multiple coordinates:
python collect_era5_history.py --csv my_points.csv --start-year 2010 --end-year 2020 --output /path/to/save --workers 4

2. Using a single coordinate directly in the terminal:
python collect_era5_history.py --lat -3.57 --lon -38.62 --start-year 2010 --end-year 2020
=============================================================================
"""

import os
import sys
import argparse
import pandas as pd
import concurrent.futures
import json
import time
import logging
from datetime import datetime

# ─── Platform Path Configuration (Depends on PC) ──────────────────────────────
current_dir = os.path.dirname(os.path.abspath(__file__))
back_dev_dir = os.path.dirname(current_dir)

# Add the src directory to the path to import the ERA5Collector class from the project
src_path = os.path.join(back_dev_dir, "src")
if not os.path.exists(src_path):
    print(f"CRITICAL ERROR: Project folder not found at: {src_path}")
    print("Make sure you are running this script in the correct platform directory.")
    sys.exit(1)

sys.path.append(src_path)
from collectors.era5_collector import ERA5Collector

# OPTIMIZED: Fetching ONLY the U and V components required to calculate wind speed
ERA5_VARIABLES = [
    "100m_u_component_of_wind",
    "100m_v_component_of_wind"
]

def setup_logging(output_dir):
    log_dir = os.path.join(output_dir, "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, f"era5_download_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")
    logging.basicConfig(
        level=logging.INFO,
        format='[%(asctime)s] %(levelname)s: %(message)s',
        handlers=[logging.FileHandler(log_file, encoding='utf-8'), logging.StreamHandler()]
    )
    return log_file

def load_progress(output_dir):
    progress_file = os.path.join(output_dir, "progress.json")
    if os.path.exists(progress_file):
        try:
            with open(progress_file, 'r') as f: return json.load(f)
        except: return {}
    return {}

def save_progress(output_dir, progress):
    progress_file = os.path.join(output_dir, "progress.json")
    with open(progress_file, 'w') as f: json.dump(progress, f, indent=4)

def save_point_mapping(output_dir, mapping):
    mapping_file = os.path.join(output_dir, "arco_point_mapping.json")
    with open(mapping_file, 'w') as f: json.dump(mapping, f, indent=4)

def load_point_mapping(output_dir):
    mapping_file = os.path.join(output_dir, "arco_point_mapping.json")
    if os.path.exists(mapping_file):
        try:
            with open(mapping_file, 'r') as f: return json.load(f)
        except: return {}
    return {}

def process_point_year(row, year, collector, output_dir, progress_lock, progress, max_retries=3):
    lat_raw = str(row['latitude']).split('#')[0].strip()
    lon_raw = str(row['longitude']).split('#')[0].strip()
    lat, lon = float(lat_raw), float(lon_raw)
    point_id = row.get('point_id', f"{lat:.4f}_{lon:.4f}")
    
    # Accept 'region' or fallback to 'regiao'
    region = str(row.get('region', row.get('regiao', 'general_default'))).lower()
    lat_str, lon_str = f"{lat:.4f}", f"{lon:.4f}"
    
    # Accept 'point' or fallback to 'ponto'
    point_num = row.get('point', row.get('ponto'))
    if point_num is not None:
        point_id_safe = f"point_{point_num}_{lat_str}_{lon_str}"
    elif 'point_id' in row:
        point_id_safe = str(row['point_id']).replace('.', '_').replace('-', 'neg_')
    else:
        point_id_safe = f"{lat_str}_{lon_str}"

    point_id_safe = point_id_safe.replace(':', '_').replace('*', '_').replace('?', '_').replace('"', '_').replace('<', '_').replace('>', '_').replace('|', '_')
    
    point_dir = os.path.join(output_dir, region, point_id_safe)
    os.makedirs(point_dir, exist_ok=True)
    
    task_id = f"{region}/{point_id_safe}/{year}"
    
    if progress.get(task_id) == "SUCCESS":
        return {'status': 'success', 'point_id': point_id, 'year': year, 'skipped': True}
    
    output_path = os.path.join(point_dir, f"era5_{year}")
    
    if os.path.exists(output_path + ".grib") or os.path.exists(output_path + ".nc"):
        return {'status': 'success', 'point_id': point_id, 'year': year, 'skipped': True}
    
    for attempt in range(max_retries):
        try:
            grib_file = collector.download_point_data(lat, lon, year=str(year), variables=ERA5_VARIABLES, output_path=output_path)
            
            point_mapping = load_point_mapping(output_dir)
            point_key = f"{lat:.6f}_{lon:.6f}"
            if collector.arco_collector and collector.arco_collector.last_point:
                point_mapping[point_key] = collector.arco_collector.last_point
                save_point_mapping(output_dir, point_mapping)
            
            with progress_lock:
                progress[task_id] = "SUCCESS"
                save_progress(output_dir, progress)
            
            logging.info(f"[OK] Point {point_id} | Year {year}: Success")
            return {'status': 'success', 'point_id': point_id, 'year': year, 'attempts': attempt + 1}
            
        except Exception as e:
            wait_time = 2 ** attempt 
            if attempt < max_retries - 1:
                logging.warning(f"[RETRY] Point {point_id} | Year {year}: Attempt failed. Waiting {wait_time}s...")
                time.sleep(wait_time)
            else:
                with progress_lock:
                    progress[task_id] = f"ERROR: {str(e)}"
                    save_progress(output_dir, progress)
                return {'status': 'failed', 'point_id': point_id, 'year': year, 'error': str(e), 'attempts': max_retries}
    
    return {'status': 'failed', 'point_id': point_id, 'year': year, 'error': 'Max retries exceeded'}

def main():
    parser = argparse.ArgumentParser(description='Massive ERA5 Collector - via Command Line')
    
    # Input Configurations (Data)
    parser.add_argument('--csv', type=str, help='[OPTIONAL] Path to the CSV file with columns: latitude, longitude')
    parser.add_argument('--lat', type=float, help='[OPTIONAL] Latitude for single point collection')
    parser.add_argument('--lon', type=float, help='[OPTIONAL] Longitude for single point collection')
    parser.add_argument('--region', type=str, default='general_collection', help='Name of the region/project to organize folders')
    
    # Time Configurations
    parser.add_argument('--start-year', type=int, required=True, help='Start year of collection (Ex: 2015)')
    parser.add_argument('--end-year', type=int, required=True, help='End year of collection (Ex: 2020)')
    
    # Computer Configurations
    parser.add_argument('--output', type=str, default='Data_dev/data/raw/era5', help='Folder where files will be saved')
    parser.add_argument('--workers', type=int, default=4, help='Number of simultaneous downloads (Recommended: 4, Max: 10)')
    parser.add_argument('--no-arco', action='store_false', dest='use_arco', help='Disable fast mode (ARCO)')
    parser.set_defaults(use_arco=True)
    parser.add_argument('--batch', type=int, choices=range(1, 9), help='Specific batch of keys (1-8) - Advanced Use')
    
    args = parser.parse_args()
    
    points = []
    if args.csv:
        if not os.path.exists(args.csv):
            csv_alt = os.path.join(back_dev_dir, args.csv)
            if os.path.exists(csv_alt): args.csv = csv_alt
            else:
                print(f"ERROR: CSV file not found at path: {args.csv}")
                return
        df = pd.read_csv(args.csv)
        points = df.to_dict('records')
        for p in points:
            if 'region' not in p and 'regiao' not in p: 
                p['region'] = args.region
    elif args.lat is not None and args.lon is not None:
        points = [{'latitude': args.lat, 'longitude': args.lon, 'point_id': f"{args.lat}_{args.lon}", 'region': args.region}]
    else:
        print("ERROR: You must provide a --csv file OR a pair of --lat and --lon coordinates")
        return

    project_root = os.path.dirname(back_dev_dir)
    full_output_dir = args.output if os.path.isabs(args.output) else os.path.join(project_root, args.output)
    os.makedirs(full_output_dir, exist_ok=True)

    log_file = setup_logging(full_output_dir)

    collector = ERA5Collector(
        temp_dir=os.path.join(back_dev_dir, "data", "temp"),
        use_arco=args.use_arco,
        batch=args.batch,
        max_keys=args.workers
    )
    
    progress = load_progress(full_output_dir)
    import threading
    progress_lock = threading.Lock()
    
    years = list(range(args.start_year, args.end_year + 1))
    tasks = []
    for i, p in enumerate(points):
        if 'point' not in p and 'ponto' not in p: 
            p['point'] = i + 1
        for y in years: tasks.append((p, y))
            
    if args.workers > 10: args.workers = 10
        
    results = {'success': 0, 'failed': 0, 'failures': []}
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as executor:
        future_to_task = {executor.submit(process_point_year, p, y, collector, full_output_dir, progress_lock, progress): (p, y) for p, y in tasks}
        completed = 0
        for future in concurrent.futures.as_completed(future_to_task):
            task = future_to_task[future]
            completed += 1
            try:
                result = future.result()
                if result['status'] == 'success': results['success'] += 1
                else:
                    results['failed'] += 1
                    results['failures'].append(result)
            except Exception as e:
                results['failed'] += 1
                
                # Try to get the point number safely, checking both 'point' and 'ponto'
                point_num = task[0].get('point', task[0].get('ponto', 'Unknown'))
                results['failures'].append({'point_id': point_num, 'year': task[1], 'error': str(e)})

    logging.info(f"PROCESS COMPLETED! Total: {len(tasks)} | Success: {results['success']} | Failed: {results['failed']}")
    if results['failures']:
        logging.warning("Check the log file to see detailed failures.")

if __name__ == "__main__":
    main()