from dataclasses import dataclass

# ==============================================================================================
# Class: Capacity
# Description: Stores the hourly capacity of a sector.
#
# Attributes:
#   sector_name      : Name of the sector [str].
#   hourly_capacity  : Maximum number of flights per hour [int].
# ==============================================================================================
@dataclass
class Capacity:
    sector_name: str
    hourly_capacity: int