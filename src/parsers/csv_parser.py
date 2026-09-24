import csv
from capacity import Capacity  # Importing your dataclass

def read_capacities_from_csv(file_path: str) -> list[Capacity]:
    """
    Reads a CSV file with the format 'Sector;Capacity' and 
    returns a list of Capacity objects.
    """
    capacities_list = []
    
    # Open the file in read mode
    with open(file_path, mode='r', encoding='utf-8') as csv_file:
        # Use DictReader and specify the ';' delimiter
        reader = csv.DictReader(csv_file, delimiter=';')
        
        for row in reader:
            # Get the sector name as a string (str)
            sector_name = str(row['Sector'])
            
            # Convert the capacity value to an integer (int)
            hourly_capacity = int(row['Capacity'])
            
            # Instantiate your Capacity class and add it to the list
            capacity_obj = Capacity(
                sector_name=sector_name, 
                hourly_capacity=hourly_capacity
            )
            capacities_list.append(capacity_obj)
            
    return capacities_list