"""
Generic script to collect historical ERA5 data for a specific point.
Dataset: reanalysis-era5-single-levels-timeseries

[HOW TO USE]
1. Change the variables in the "[MODIFY HERE]" block below.
2. Ensure the cds_keys.py file is in the SAME folder where you are running this script.
3. Run the script in the terminal: python collect_era5_single_point.py
"""

import os
import sys
import zipfile
import logging
import time
import importlib.util as _ilu
from datetime import datetime
from itertools import cycle
import threading
import cdsapi

# ==============================================================================
# ⚠️ [MODIFY HERE] - USER CONFIGURATIONS
# Change the values below according to your collection needs.
# ==============================================================================
LAT         = -3.5342                 # Insert your point's Latitude
LON         = -38.6213                 # Insert your point's Longitude
REGION      = "YOUR_REGION_NAME"           # Folder name inside Results
POINT_ID    = 1                        # Point ID for filename organization
DATE_RANGE  = "2005-01-01/2014-12-31"  # Period: "YEAR-MONTH-DAY/YEAR-MONTH-DAY"
# ==============================================================================

# ─── Path Configuration (Universal and Foolproof) ─────────────────────────────
terminal_dir = os.getcwd()

# Load API keys dynamically from the same folder
try:
    _keys_path = os.path.join(terminal_dir, "cds_keys.py")
    _spec = _ilu.spec_from_file_location("cds_keys", _keys_path)
    _cds_keys = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_cds_keys)
    GET_ALL_KEYS = _cds_keys.GET_ALL_KEYS
except Exception as e:
    raise RuntimeError(f"ERROR: cds_keys.py not found at {_keys_path}. Please make sure the file is in the same folder as this script.") from e

# ─── Output and Logging Configuration ─────────────────────────────────────────
# simplified path to "Results"
OUTPUT_BASE = os.path.join(terminal_dir, "Results", REGION)
os.makedirs(OUTPUT_BASE, exist_ok=True)

# Generate unique filename based on point info to prevent overwriting
file_id = f"point_{POINT_ID}_lat_{LAT}_lon_{LON}".replace(".", "_").replace("-", "neg_")
final_csv = os.path.join(OUTPUT_BASE, f"era5_{file_id}.csv")
temp_file = os.path.join(OUTPUT_BASE, f"temp_{file_id}.file")

# Logging setup
log_dir = os.path.join(OUTPUT_BASE, "logs")
os.makedirs(log_dir, exist_ok=True)
log_file = os.path.join(log_dir, f"log_{file_id}.log")

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s: %(message)s",
    handlers=[
        logging.FileHandler(log_file, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)

# ─── Advanced Configurations ──────────────────────────────────────────────────
CDS_URL     = "https://cds.climate.copernicus.eu/api"
MAX_RETRIES = 5
VARIABLES   = ["100m_u_component_of_wind", "100m_v_component_of_wind"]

# ─── Script Logic ─────────────────────────────────────────────────────────────

_thread_local = threading.local()
_key_lock     = threading.Lock()
all_keys      = GET_ALL_KEYS()
_key_cycle    = cycle(all_keys)

def get_client():
    if not hasattr(_thread_local, "client"):
        with _key_lock:
            key = next(_key_cycle)
        logging.info(f"Using CDS key: ...{key[-8:]}")
        _thread_local.client = cdsapi.Client(
            url=CDS_URL, key=key, quiet=False, verify=True,
        )
    return _thread_local.client

def download_historic():
    if os.path.exists(final_csv) and os.path.getsize(final_csv) > 100_000:
        logging.info(f"File already exists: {final_csv}")
        return True

    request = {
        "variable": VARIABLES,
        "location": {"longitude": LON, "latitude": LAT},
        "date": [DATE_RANGE],
        "data_format": "csv",
    }

    logging.info("=" * 60)
    logging.info(f"ERA5 COLLECTION - {REGION} (Point {POINT_ID})")
    logging.info(f"Output: {final_csv}")
    logging.info("=" * 60)

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            client = get_client()
            result = client.retrieve("reanalysis-era5-single-levels-timeseries", request)
            result.download(temp_file)

            if zipfile.is_zipfile(temp_file):
                with zipfile.ZipFile(temp_file, "r") as z:
                    inner = z.namelist()[0]
                    z.extract(inner, OUTPUT_BASE)
                    extracted = os.path.join(OUTPUT_BASE, inner)
                    if os.path.exists(final_csv): os.remove(final_csv)
                    os.rename(extracted, final_csv)
                os.remove(temp_file)
            else:
                if os.path.exists(final_csv): os.remove(final_csv)
                os.rename(temp_file, final_csv)
            return True

        except Exception as e:
            if os.path.exists(temp_file):
                try: os.remove(temp_file)
                except: pass
            wait = min(2 ** attempt, 60)
            if attempt < MAX_RETRIES:
                logging.warning(f"Attempt {attempt} failed: {e}. Waiting {wait}s...")
                time.sleep(wait)
                if hasattr(_thread_local, "client"): del _thread_local.client
            else:
                logging.error(f"FINAL ERROR: {e}")
                return False
    return False

def verify_download():
    import pandas as pd
    try:
        df = pd.read_csv(final_csv)
        logging.info(f"VERIFICATION: ✓ {len(df)} lines collected.")
    except Exception as e:
        logging.error(f"Error verifying file: {e}")

if __name__ == "__main__":
    if download_historic():
        verify_download()
    else:
        sys.exit(1)