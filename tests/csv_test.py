import pytest
from pathlib import Path

# Adjust this import according to your project's actual path
from src.parsers.csv_parser import read_capacities_from_csv
from src.models.capacity import Capacity

# We use 'r' before the quotes to indicate it is a "raw string".
# This prevents issues with backslashes in Windows file paths.
REAL_CSV_PATH = r"C:\Users\callo\OneDrive\Escritorio\UNIVERSIDAD\PGTA\capacity_sector_level(Recuperado automáticamente).csv"

def test_read_real_csv_file():
    """Tests the capacity reader using the specific real CSV file, expecting a tuple of two lists."""
    file_path = Path(REAL_CSV_PATH)
    
    # Check that the file exists at the given path before trying to read it
    assert file_path.exists(), f"File not found at: {REAL_CSV_PATH}"
    
    # Execute your function passing the file path and unpack the resulting tuple
    valid_capacities, invalid_records = read_capacities_from_csv(str(file_path))
    
    # Verify that it read at least one valid row (the file is not empty)
    assert len(valid_capacities) > 0, "No valid capacities were found, or the file is empty"
    
    # Verify that invalid_records is returned as a list (even if it is empty)
    assert isinstance(invalid_records, list)
    
    # Verify that the first element in the valid list is actually a Capacity object
    first_capacity = valid_capacities[0]
    assert isinstance(first_capacity, Capacity)
    
    # Check that the data types were converted correctly
    assert isinstance(first_capacity.sector_name, str)
    assert isinstance(first_capacity.hourly_capacity, int)
    
    # Optional: Print to the console how many sectors were loaded and how many failed
    # Note: Prints in pytest are only visible if you run it with the '-s' flag (e.g., pytest -s)
    print(f"\nSuccessfully loaded {len(valid_capacities)} valid sectors.")
    print(f"Failed to load {len(invalid_records)} sectors due to formatting errors.")
    print(invalid_records)  # This will show the details of the invalid records for debugging purposes