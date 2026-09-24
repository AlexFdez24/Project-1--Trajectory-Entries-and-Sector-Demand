import csv
from src.models.capacity import Capacity

def read_capacities_from_csv(file_path: str) -> tuple[list[Capacity], list[dict]]:
    """
    Reads a CSV file containing sector capacities.
    Accepts integers and single-decimal floats (e.g., 43.5).
    Rejects strings with multiple dots (giant numbers) or invalid text.
    """
    valid_capacities = []
    invalid_records = []
    
    with open(file_path, mode='r', encoding='utf-8') as csv_file:
        reader = csv.DictReader(csv_file, delimiter=';') 
        
        for row in reader:
            sector_name = str(row['Sector'])
            raw_capacity = str(row['Capacity']).strip()
            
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
                
                # Cap the maximum value at 999
                hourly_capacity = min(hourly_capacity, 999)
                
                # Instantiate Capacity and add to the valid list
                capacity_obj = Capacity(
                    sector_name=sector_name, 
                    hourly_capacity=hourly_capacity
                )
                valid_capacities.append(capacity_obj)
                
            except ValueError:
                # Catch any other conversion errors (e.g., letters or empty strings)
                invalid_records.append({
                    'sector_name': sector_name,
                    'raw_capacity': raw_capacity,
                    'error': 'ValueError: could not convert to number'
                })
                
    return valid_capacities, invalid_records