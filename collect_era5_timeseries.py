"""
Massive ERA5 Collection Script - Timeseries.
Dataset: reanalysis-era5-single-levels-timeseries

=============================================================================
⚠️ [NO NEED TO MODIFY THIS CODE]
This script runs via the Terminal. Configuration is done through parameters.

TERMINAL USAGE EXAMPLES:

1. Using a CSV file with multiple coordinates:
python collect_era5_timeseries.py --csv <PATH_TO_CSV> --start-year 2010 --workers 5

2. Using a single coordinate directly in the terminal:
python collect_era5_timeseries.py --lat -3.7 --lon -38.5 --start-year 2020 --end-year 2023 --region "MyRegion"
=============================================================================
"""

import os
import sys
import csv
import argparse
import cdsapi
import concurrent.futures
import logging
import threading
import time
import zipfile
from datetime import datetime
from itertools import cycle
import importlib.util as _ilu

# ─── Path Configuration (Automatic) ───────────────────────────────────────────
current_dir = os.path.dirname(os.path.abspath(__file__))
back_dev_dir = os.path.dirname(os.path.dirname(current_dir))
project_root = os.path.dirname(back_dev_dir)

# Load access keys dynamically
try:
    _keys_path = os.path.join(back_dev_dir, "src", "collectors", "cds_keys.py")
    _spec = _ilu.spec_from_file_location("cds_keys", _keys_path)
    _cds_keys = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_cds_keys)
    GET_ALL_KEYS = _cds_keys.GET_ALL_KEYS
except Exception as e:
    raise RuntimeError(f"ERROR: cds_keys.py not found at {_keys_path}. Check your API keys.") from e

# ─── Default Variables ────────────────────────────────────────────────────────
# OPTIMIZED: Fetching ONLY the U and V components required to calculate wind speed
VARIABLES = [
    "100m_u_component_of_wind",
    "100m_v_component_of_wind",
]

CDS_URL = "https://cds.climate.copernicus.eu/api"

# ─── Logging and Key Management ───────────────────────────────────────────────
def setup_logging(output_dir):
    log_dir = os.path.join(output_dir, "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, f"cds_timeseries_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")
    logging.basicConfig(
        level=logging.INFO,
        format="[%(asctime)s] %(levelname)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )
    return log_file

_thread_local = threading.local()
_key_lock = threading.Lock()
_key_cycle = None

def get_client():
    if not hasattr(_thread_local, "client"):
        with _key_lock:
            key = next(_key_cycle)
        logging.info(f"[{threading.current_thread().name}] Using key: ...{key[-8:]}")
        _thread_local.client = cdsapi.Client(
            url=CDS_URL,
            key=key,
            quiet=False,
            verify=True,
        )
    return _thread_local.client

# ─── Download Logic ───────────────────────────────────────────────────────────
def download_point(point_info: dict, date_range: str, output_dir: str, max_retries: int = 3):
    lat = point_info["latitude"]
    lon = point_info["longitude"]
    n = point_info.get("point", "X")
    region = point_info.get("region", "default")
    thread_name = threading.current_thread().name

    coord_id = f"{lat:.4f}_{lon:.4f}".replace(".", "_").replace("-", "neg_")
    p_id = f"point_{n}_{coord_id}"
    point_dir = os.path.join(output_dir, region, p_id)
    os.makedirs(point_dir, exist_ok=True)
    
    final_csv = os.path.join(point_dir, "era5_timeseries.csv")
    temp_download = os.path.join(point_dir, "download_temp.file")

    if os.path.exists(final_csv) and os.path.getsize(final_csv) > 1000:
        logging.info(f"[{thread_name}] Point {n} ({lat}, {lon}): File already exists. Skipping.")
        return {"status": "skipped", "point": n}

    request = {
        "variable": VARIABLES,
        "location": {"longitude": lon, "latitude": lat},
        "date": [date_range],
        "data_format": "csv",
    }

    for attempt in range(max_retries):
        try:
            logging.info(f"[{thread_name}] Point {n} ({lat:.4f}, {lon:.4f}): Downloading (Attempt {attempt+1}/{max_retries})...")
            client = get_client()
            result = client.retrieve("reanalysis-era5-single-levels-timeseries", request)
            result.download(temp_download)
            
            if zipfile.is_zipfile(temp_download):
                logging.info(f"[{thread_name}] Point {n}: Extracting ZIP file...")
                with zipfile.ZipFile(temp_download, 'r') as z:
                    file_in_zip = z.namelist()[0]
                    z.extract(file_in_zip, point_dir)
                    extracted_path = os.path.join(point_dir, file_in_zip)
                    if os.path.exists(final_csv): os.remove(final_csv)
                    os.rename(extracted_path, final_csv)
                os.remove(temp_download)
            else:
                if os.path.exists(final_csv): os.remove(final_csv)
                os.rename(temp_download, final_csv)

            logging.info(f"[{thread_name}] Point {n}: ✓ Successfully completed!")
            return {"status": "success", "point": n, "file": final_csv}

        except Exception as e:
            if os.path.exists(temp_download):
                try: os.remove(temp_download)
                except: pass
            
            wait = 2 ** attempt
            if attempt < max_retries - 1:
                logging.warning(f"[{thread_name}] Point {n}: Failed. Waiting {wait}s... Error: {e}")
                time.sleep(wait)
            else:
                logging.error(f"[{thread_name}] Point {n}: DEFINITIVE ERROR after {max_retries} attempts: {e}")
                return {"status": "failed", "point": n, "error": str(e)}

    return {"status": "failed", "point": n, "error": "Attempt limit exceeded"}

# ─── Terminal Initialization ──────────────────────────────────────────────────
def main():
    global _key_cycle

    parser = argparse.ArgumentParser(description='Massive ERA5 Timeseries Collector')
    parser.add_argument('--csv', type=str, help='Path to the CSV file with latitudes and longitudes')
    parser.add_argument('--lat', type=float, help='Latitude (to collect a single point)')
    parser.add_argument('--lon', type=float, help='Longitude (to collect a single point)')
    parser.add_argument('--region', type=str, default='general_collection', help='Base folder name to organize data')
    parser.add_argument('--start-year', type=int, required=True, help='Start year (Ex: 2010)')
    parser.add_argument('--end-year', type=int, help='End year (Ex: 2024). Default: Current year.')
    parser.add_argument('--output', type=str, default='Data_dev/data/raw/era5_timeseries', help='Folder to save files')
    parser.add_argument('--workers', type=int, default=10, help='Simultaneous downloads (Default: 10)')

    args = parser.parse_args()

    end_year = args.end_year if args.end_year else datetime.now().year
    date_range = f"{args.start_year}-01-01/{end_year}-12-31"

    points = []
    if args.csv:
        csv_path = args.csv if os.path.exists(args.csv) else os.path.join(back_dev_dir, args.csv)
        if not os.path.exists(csv_path):
            print(f"ERROR: CSV file not found: {args.csv}")
            return
                
        with open(csv_path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader, start=1):
                p = {
                    "point": i,
                    "latitude": float(row["latitude"]),
                    "longitude": float(row["longitude"]),
                    # Accepts 'region' or falls back to 'regiao' in case user's CSV is in Portuguese
                    "region": row.get('region', row.get('regiao', args.region))
                }
                points.append(p)
    elif args.lat is not None and args.lon is not None:
        points = [{
            "point": 1,
            "latitude": args.lat,
            "longitude": args.lon,
            "region": args.region,
        }]
    else:
        print("ERROR: You must provide either --csv OR the coordinates --lat and --lon.")
        return

    full_output_dir = args.output if os.path.isabs(args.output) else os.path.join(project_root, args.output)
    os.makedirs(full_output_dir, exist_ok=True)
    log_file = setup_logging(full_output_dir)

    all_keys = GET_ALL_KEYS()
    _key_cycle = cycle(all_keys)

    logging.info("=" * 60)
    logging.info(f"STARTING ERA5 TIMESERIES COLLECTION")
    logging.info(f"Period   : {date_range}")
    logging.info(f"Points   : {len(points)}")
    logging.info(f"Workers  : {args.workers}")
    logging.info(f"Output   : {full_output_dir}")
    logging.info("=" * 60)

    results = {"success": 0, "skipped": 0, "failed": 0, "failures": []}

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(download_point, p, date_range, full_output_dir): p for p in points}
        for future in concurrent.futures.as_completed(futures):
            p = futures[future]
            try:
                res = future.result()
                if res["status"] == "success": results["success"] += 1
                elif res["status"] == "skipped": results["skipped"] += 1
                else:
                    results["failed"] += 1
                    results["failures"].append(res)
            except Exception as e:
                logging.error(f"Critical error on point {p}: {e}")
                results["failed"] += 1
                results["failures"].append({"point": p.get("point"), "error": str(e)})

    logging.info("=" * 60)
    logging.info("OPERATION SUMMARY")
    logging.info(f"  Successes : {results['success']}")
    logging.info(f"  Skipped   : {results['skipped']}")
    logging.info(f"  Failures  : {results['failed']}")
    if results["failures"]:
        for f in results["failures"]:
            logging.warning(f"  - Point {f.get('point')}: {f.get('error','?')}")
    logging.info("=" * 60)

if __name__ == "__main__":
    main()