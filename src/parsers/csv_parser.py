import csv
from src.models.capacity import Capacity

MAX_CAPACITY = 999

# ==================================================================================================================
# Function: read_capacities_from_csv
# Description: Reads and validates sector capacity data from a CSV file (Sector Capacity), returning valid Capacity 
#              instances alongside detailed error records for malformed, non-positive, or missing entries.
#
# Inputs:
#   file_path : Path to the CSV file containing sector capacities [str].
#
# Outputs:
#   tuple     : Tuple containing two elements:
#               - List of valid capacity objects [list[Capacity]].
#               - List of dictionaries detailing invalid rows and errors [list[dict]].
# ==================================================================================================================
def read_capacities_from_csv(file_path: str) -> tuple[list[Capacity], list[dict]]:
    valid_capacities = []
    invalid_records = []

    with open(file_path, mode='r', encoding='utf-8') as csv_file:
        reader = csv.DictReader(csv_file, delimiter=';')

        for row in reader:
            sector_name = str(row['Sector']).strip()
            raw_capacity = str(row['Capacity']).strip()

            # 0. A capacity without sector name cannot be used
            if not sector_name:
                invalid_records.append({
                    'sector_name': sector_name,
                    'raw_capacity': raw_capacity,
                    'error': 'ValueError: empty sector name'
                })
                continue

            # 1. Filter out giant numbers or malformed strings with multiple dots
            if raw_capacity.count('.') > 1:
                invalid_records.append({
                    'sector_name': sector_name,
                    'raw_capacity': raw_capacity,
                    'error': 'ValueError: multiple dots found, unsupported format'
                })
                continue

            # 2. Attempt to parse standard integers or single-decimal floats
            try:
                hourly_capacity = int(float(raw_capacity))
            except (ValueError, OverflowError):
                # Letters, empty strings, nan, inf...
                invalid_records.append({
                    'sector_name': sector_name,
                    'raw_capacity': raw_capacity,
                    'error': 'ValueError: could not convert to number'
                })
                continue

            # 3. A capacity of zero (or negative) means "no declared capacity"
            if hourly_capacity <= 0:
                invalid_records.append({
                    'sector_name': sector_name,
                    'raw_capacity': raw_capacity,
                    'error': 'ValueError: capacity must be greater than zero'
                })
                continue

            hourly_capacity = min(hourly_capacity, MAX_CAPACITY)

            valid_capacities.append(
                Capacity(sector_name=sector_name, hourly_capacity=hourly_capacity)
            )

    return valid_capacities, invalid_records