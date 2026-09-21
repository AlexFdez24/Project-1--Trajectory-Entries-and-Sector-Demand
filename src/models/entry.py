from dataclasses import dataclass
from datetime import datetime


@dataclass
class Entry:
    flight_id: int
    callsign: str
    sector_name: str

    entry_time: datetime
    exit_time: datetime

    @property
    def duration(self) -> float:
        return (
            self.exit_time - self.entry_time
        ).total_seconds()