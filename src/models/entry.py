from dataclasses import dataclass
from datetime import datetime

# ========================================================================================================
# Class: Entry
# Description: Stores the entry, exit, and transit time details of a flight traversing a specific sector.
#
# Attributes:
#   flight_identifier : Numerical ID of the flight [int].
#   call_sign         : Radiotelephony flight identifier [str].
#   sector_name       : Name of the sector entered [str].
#   entry_time        : Time when the flight enters the sector [datetime].
#   exit_time         : Time when the flight exits the sector [datetime].
#   duration_seconds  : Total time spent inside the sector in seconds [float].
# ========================================================================================================

@dataclass
class Entry:
    flight_identifier: int
    call_sign: str
    sector_name: str
    entry_time: datetime
    exit_time: datetime
    duration_seconds: float