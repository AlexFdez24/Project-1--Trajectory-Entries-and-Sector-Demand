from dataclasses import dataclass
from datetime import datetime


@dataclass
class Entry:
    flight_identifier: int
    call_sign: str

    sector_name: str

    entry_time: datetime
    exit_time: datetime

    duration_seconds: float