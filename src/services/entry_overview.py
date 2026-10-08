"""Fast lookup of trajectory entries by sector and time window."""

from bisect import bisect_left
from collections import defaultdict
from datetime import datetime

from src.models.entry import Entry


class EntryIndex:
    def __init__(self, entries: list[Entry]) -> None:
        groups: dict[str, list[Entry]] = defaultdict(list)
        for entry in entries:
            groups[entry.sector_name].append(entry)

        self._entries = {}
        self._times = {}
        for sector, sector_entries in groups.items():
            sector_entries.sort(key=lambda entry: (entry.entry_time, entry.flight_identifier))
            self._entries[sector] = sector_entries
            self._times[sector] = [entry.entry_time for entry in sector_entries]

    def count(self, sector: str, start: datetime, end: datetime) -> int:
        """Count entries occurring in the half-open interval [start, end)."""
        times = self._times.get(sector, ())
        return bisect_left(times, end) - bisect_left(times, start)

    def for_sector(self, sector: str, start: datetime, end: datetime) -> list[Entry]:
        times = self._times.get(sector, ())
        left = bisect_left(times, start)
        right = bisect_left(times, end)
        return self._entries.get(sector, [])[left:right]
