import os
import sys
import pandas as pd
import numpy as np
import cfgrib
import warnings

# Mute cfgrib warnings to keep the console clean
warnings.filterwarnings("ignore")

def process_file(path):
    """
    Identifies the file type (CSV or GRIB), calculates wind speed, 
    and saves a standardized version.
    """
    # 1. Identify if it is CSV or GRIB
    is_grib = path.lower().endswith(('.grib', '.grb'))
    output_path = path.rsplit('.', 1)[0] + "_formatted.csv"
    
    print(f"--- Processing: {os.path.basename(path)} ---")

    try:
        if is_grib:
            # Logic for GRIB (using cfgrib)
            datasets = cfgrib.open_datasets(path)
            dfs = [ds.to_dataframe().reset_index() for ds in datasets]
            df = pd.concat(dfs, axis=0)
        else:
            # Logic for CSV
            df = pd.read_csv(path)

        # 2. Column Standardization (Time and Wind)
        # Looking for common ERA5 column names
        time_col = next((c for c in df.columns if c in ['valid_time', 'time']), None)
        u_col = next((c for c in df.columns if 'u100' in c or c == 'u10'), None)
        v_col = next((c for c in df.columns if 'v100' in c or c == 'v10'), None)

        if not all([time_col, u_col, v_col]):
            print(f"❌ Error: Required columns (time, u, v) not found in {path}")
            return

        # 3. Wind Speed Calculation and Cleanup
        # Formula: sqrt(u^2 + v^2)
        df['wind_speed'] = np.sqrt(df[u_col]**2 + df[v_col]**2)
        df['date'] = df[time_col]
        
        # Keep only the essential columns
        final_df = df[['latitude', 'longitude', 'wind_speed', 'date']]
        
        # 4. Save Output
        final_df.to_csv(output_path, index=False)
        print(f"✅ Success! Saved at: {output_path}")

    except Exception as e:
        print(f"❌ Failed to process {path}: {e}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python format_era5_data.py <file_path_or_directory_path>")
    else:
        target = sys.argv[1]
        if os.path.isfile(target):
            process_file(target)
        elif os.path.isdir(target):
            # If target is a directory, process all CSVs and GRIBs inside it
            files_to_process = [f for f in os.listdir(target) if f.lower().endswith(('.grib', '.grb', '.csv'))]
            
            if not files_to_process:
                print(f"⚠️ No valid GRIB or CSV files found in: {target}")
            else:
                for f in files_to_process:
                    process_file(os.path.join(target, f))