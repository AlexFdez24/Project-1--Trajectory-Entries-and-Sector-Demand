from dataclasses import dataclass
from datetime import datetime

from dataclasses import dataclass
from datetime import datetime


# ==========================================================================================================
# Class: Demand
# Description: Represents the traffic demand and capacity state for a sector during a specific time window.
#
# Attributes:
#   sector_name  : Name of the sector [str].
#   window_start : Start time of the evaluation window [datetime].
#   window_end   : End time of the evaluation window [datetime].
#   demand       : Number of requested flights [int].
#   capacity     : Max allowed flights; None if unconstrained [float | None].
#
# Properties:
#   overloaded   : True if demand exceeds capacity; False if capacity is None [bool].
# ==========================================================================================================
@dataclass
class Demand:
    sector_name: str
    window_start: datetime
    window_end: datetime
    demand: int
    capacity: float | None = None

    @property
    def overloaded(self) -> bool:
        if self.capacity is None:
            return False

        return self.demand > self.capacity

    @property
    def excess(self) -> float:
        """Entries above capacity (0 when not overloaded or no capacity)."""
        if not self.overloaded:
            return 0.0

        return self.demand - self.capacity
