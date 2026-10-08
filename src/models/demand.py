from dataclasses import dataclass
from datetime import datetime

from dataclasses import dataclass
from datetime import datetime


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
