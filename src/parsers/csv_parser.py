import csv
from src.models.capacity import Capacity

def read_capacities_from_csv(file_path: str) -> list[Capacity]:
    capacities_list = []
    
    with open(file_path, mode='r', encoding='utf-8') as csv_file:
        reader = csv.DictReader(csv_file, delimiter=';')
        
        for row in reader:
            sector_name = str(row['Sector'])
            
            hourly_capacity = int(row['Capacity'])
            
            capacity_obj = Capacity(
                sector_name=sector_name, 
                hourly_capacity=hourly_capacity
            )
            capacities_list.append(capacity_obj)
            
    return capacities_list