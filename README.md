# 🌬️ New-Data-Insertion — ERA5 Wind Data Collection Toolkit

> A lightweight toolkit for fetching, collecting, and formatting ERA5 reanalysis climate data from the Copernicus Climate Data Store (CDS), designed as a companion to the TenProject offshore wind analysis platform.

---

## 📋 Table of Contents

- [Overview](#overview)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
- [Output Structure](#output-structure)
- [File Reference](#file-reference)

---

## Overview

This repository provides a set of Python scripts to simplify the extraction and formatting of ERA5 reanalysis data from the [Copernicus Climate Data Store](https://cds.climate.copernicus.eu/). It supports:

- **Single-point** time series data collection
- **Historical** bulk data collection
- **Automatic formatting** of raw `.nc` downloads into clean `.csv` files ready for analysis

---

## Prerequisites

- Python **3.8+**
- A free account at [https://cds.climate.copernicus.eu/profile](https://cds.climate.copernicus.eu/profile)
- Your CDS **API key** and **UID** (available on your profile page)

---

## Installation

1. **Clone this repository:**

```bash
git clone https://github.com/Vitor-L-Rocha/New-Data-Insertion.git
cd New-Data-Insertion
```

2. **Install the required dependencies:**

```bash
pip install -r requirements.txt
```

> ⚠️ Make sure all packages in `requirements.txt` are installed before running any scripts.

---

## Configuration

### 1. Set up your CDS credentials

Open the `cds_keys.py` file and replace the placeholder strings with your actual API key(s) from your Copernicus profile at [https://cds.climate.copernicus.eu/profile](https://cds.climate.copernicus.eu/profile):

```python
# cds_keys.py

def GET_ALL_KEYS():
    return [
        "your-api-key-here",       # primary key
        "your-api-key-2-here",     # optional: add more keys for rotation
    ]
```

You can add as many keys as you have. If you only have one, just leave a single entry in the list.

> 🔐 **Keep this file private.** Never commit your credentials to a public repository.

---

### 2. Configure your data request

Open `collect_era5_single_point.py` and edit the parameters to match your target location and time range:

```python
# collect_era5_single_point.py

LATITUDE  = -7.115    # Your target latitude
LONGITUDE = -34.863   # Your target longitude

START_DATE = "2020-01-01"
END_DATE   = "2023-12-31"
```

Save the file after making your changes.

---

## Usage

### Step 1 — Collect ERA5 data

Run the collection script:

```bash
python collect_era5_single_point.py
```

This will connect to the CDS API, submit the data request, and download the results. A `results/` folder will be created automatically, and the raw output file (`.nc` or `.csv`) will be saved inside it.

---

### Step 2 — Format the data

Once the download is complete, run the formatting script by passing the path to the result file:

```bash
python format_era5_data.py "results/your_output_file.nc"
```

A **formatted `.csv` file** will be generated in the same `results/` folder, cleaned and ready for analysis or integration with TenProject.

---

## Output Structure

```
New-Data-Insertion/
│
├── results/
│   ├── raw_era5_output.nc          ← Raw file downloaded from CDS
│   └── formatted_era5_output.csv  ← Formatted, analysis-ready CSV
│
├── cds_keys.py                     ← Your CDS credentials (keep private)
├── collect_era5_single_point.py    ← Single-point data collector
├── collect_era5_history.py         ← Historical bulk data collector
├── collect_era5_timeseries.py      ← Time series data collector
├── format_era5_data.py             ← Data formatter
└── requirements.txt                ← Python dependencies
```

---

## File Reference

| File | Description |
|------|-------------|
| `cds_keys.py` | Stores your CDS UID and API key for authentication |
| `collect_era5_single_point.py` | Fetches ERA5 data for a single geographic coordinate and time range |
| `collect_era5_history.py` | Fetches historical ERA5 data in bulk |
| `collect_era5_timeseries.py` | Fetches ERA5 data as a continuous time series |
| `format_era5_data.py` | Converts and formats raw output into a structured CSV |
| `requirements.txt` | Lists all Python dependencies required to run the scripts |

---

## License

This project is private. All rights reserved.
