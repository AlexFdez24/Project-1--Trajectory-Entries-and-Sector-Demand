from dataclasses import dataclass


@dataclass
class Capacity:
    sector_name: str
    hourly_capacity: int