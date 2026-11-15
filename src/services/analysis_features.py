from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Mapping

from shapely.geometry import Point

from src.models.entry import Entry
from src.models.sectors import Airspace, OperationalSector
from src.models.trajectory import Trajectory, TrajectorySegment
from src.services.demand_calculator import EntryWindowIndex, scaled_capacity

# ==============================================================================================
# Class: TrackPoint
# Description: Represents a sampled point along a flight trajectory.
#
# Attributes:
#   moment       : Timestamp of the sampled trajectory position [datetime].
#   latitude     : Latitude coordinate of the aircraft position [float].
#   longitude    : Longitude coordinate of the aircraft position [float].
#   flight_level : Flight level of the aircraft position [float].
# ==============================================================================================
@dataclass(frozen=True)
class TrackPoint:
    moment: datetime
    latitude: float
    longitude: float
    flight_level: float

# ==============================================================================================
# Class: ExitAssessment
# Description: Stores the evidence-based explanation assigned to a detected sector exit.
#
# Attributes:
#   kind        : Machine-readable category assigned to the exit assessment [str].
#   label       : Short human-readable title for the exit assessment [str].
#   description : Detailed explanation supporting the exit assessment [str].
# ==============================================================================================
@dataclass(frozen=True)
class ExitAssessment:
    kind: str
    label: str
    description: str

# ======================================================================================================
# Function: classify_exit_reason
# Description: Explain an existing exit timestamp using COS/CFG and nearby SO6 legs. The detector uses
#              the earliest geometric exit or sector deactivation. Endpoints at a COS boundary are
#              therefore *not necessarily* crossings. A geometric crossing is reported only if SO6
#              positions immediately on either side of the timestamp confirm inside -> outside the 3D
#              volume. Otherwise return a conservative label rather than guessing.
#
# Inputs:
#   entry : Entry
#   trajectory : Trajectory
#   sector : not specified
#   airspace : Airspace
#
# Outputs:
#   return : ExitAssessment
# ======================================================================================================
def classify_exit_reason(
    entry: Entry,
    trajectory: Trajectory,
    sector,
    airspace: Airspace,
) -> ExitAssessment:
    exit_at = entry.exit_time

    interval = next(
        (
            (start, end)
            for start, end in airspace.active_intervals_for_sector(entry.sector_name)
            if start <= entry.entry_time < end
        ),
        None,
    )
    if interval is not None and interval[1] == exit_at:
        just_before = exit_at - timedelta(microseconds=1)
        for period in airspace.opening_periods:
            if not (period.start <= just_before < period.end):
                continue
            previous = airspace.configurations.get(
                (period.acc_name, period.configuration_name)
            )
            if previous is None or entry.sector_name not in previous.sector_names:
                continue
            next_config = airspace.active_configuration(period.acc_name, exit_at)
            if next_config is not None and entry.sector_name not in next_config.sector_names:
                return ExitAssessment(
                    "configuration_change", "Removed by configuration change",
                    f"COS/CFG removes {entry.sector_name} at {exit_at:%H:%M:%S}. "
                    "The square marks the aircraft's position when this sector stops being active, "
                    "not a geometric boundary crossing.",
                )
        return ExitAssessment(
            "sector_closed", "Sector deactivated",
            f"{entry.sector_name} stops being active in COS at {exit_at:%H:%M:%S}. "
            "The square marks the end of the operational stay, not a geometric exit.",
        )

    if sector is not None and sector.volumes:
        before = position_at(trajectory, exit_at - timedelta(seconds=1))
        after = position_at(trajectory, exit_at + timedelta(seconds=1))
        if before is not None and after is not None:
            def inside(point: TrackPoint) -> bool:
                location = Point(point.longitude, point.latitude)
                return any(
                    volume.contains_level(point.flight_level)
                    and volume.polygon.covers(location)
                    for volume in sector.volumes
                )

            if inside(before) and not inside(after):
                after_location = Point(after.longitude, after.latitude)
                if any(volume.polygon.covers(after_location) for volume in sector.volumes):
                    return ExitAssessment(
                        "vertical_exit", "Flight-level boundary crossing",
                        "SO6 positions on either side of the exit show the aircraft "
                        "leaving the sector volume through a flight-level boundary. "
                        "The 2D map does not show altitude.",
                    )
                return ExitAssessment(
                    "boundary_exit", "Geographic boundary crossing",
                    "SO6 positions on either side of the exit show the aircraft "
                    "crossing the horizontal sector boundary.",
                )

    if trajectory.segments:
        _, last = segment_endpoints(trajectory.segments[-1])
        if exit_at == last.moment:
            return ExitAssessment(
                "track_end", "End of recorded trajectory",
                "The SO6 trajectory ends at this timestamp. A geometric exit "
                "cannot be confirmed from the available data.",
            )

    return ExitAssessment(
        "unconfirmed", "End of stay (reason unconfirmed)",
        "The detector records the end of this stay, but nearby SO6 points do "
        "not establish a unique boundary crossing or sector deactivation. "
        "The marker must not be interpreted as a confirmed physical exit.",
    )

# ==============================================================================================
# Class: Hotspot
# Description: Represents a sector and time window identified as a demand hotspot.
#
# Attributes:
#   sector   : Name of the sector associated with the demand record [str].
#   start    : Start of the time window [datetime].
#   end      : End of the time window [datetime].
#   entries  : Number of aircraft entries during the time window [int].
#   capacity : Available or configured sector capacity [float].
# ==============================================================================================
@dataclass(frozen=True)
class Hotspot:
    sector: str
    start: datetime
    end: datetime
    entries: int
    capacity: float

    @property
    def utilisation(self) -> float:
        return self.entries / self.capacity

    @property
    def excess(self) -> float:
        return self.entries - self.capacity

# ==============================================================================================
# Class: ConfigurationChange
# Description: Represents an operational sector-configuration change.
#
# Attributes:
#   minute  : Minute offset at which the configuration change occurs [int].
#   centre  : Air traffic control centre associated with the change [str].
#   before  : Configuration active before the change [str | None].
#   after   : Configuration active after the change [str | None].
#   added   : Sectors added by the configuration change [tuple[str, ...]].
#   removed : Sectors removed by the configuration change [tuple[str, ...]].
# ==============================================================================================
@dataclass(frozen=True)
class ConfigurationChange:
    minute: int
    centre: str
    before: str | None
    after: str | None
    added: tuple[str, ...]
    removed: tuple[str, ...]

    @property
    def summary(self) -> str:
        before = self.before or "Closed"
        after = self.after or "Closed"
        changes = []
        if self.added:
            changes.append("+" + ", ".join(self.added))
        if self.removed:
            changes.append("−" + ", ".join(self.removed))
        suffix = "  ·  " + "  ·  ".join(changes) if changes else ""
        return f"{self.centre}: {before} → {after}{suffix}"

# =========================================================================================================
# Function: flight_inspector_display_sector
# Description: Return a *display-only* sector for the flight's vertical interval. This is a 2D projection
#              of the airblocks intersecting the FL range between entry and end-of-stay. It is
#              deliberately NOT a single-FL slice. Closed boundaries here are only for drawing: an end
#              point exactly at the top of a volume must not make the sector vanish. The operational
#              detector still uses its original half-open vertical intervals.
#
# Inputs:
#   sector : OperationalSector | None
#   entry_position : TrackPoint | None
#   exit_position : TrackPoint | None
#
# Outputs:
#   return : OperationalSector | None
# =========================================================================================================
def flight_inspector_display_sector(
    sector: OperationalSector | None,
    entry_position: TrackPoint | None,
    exit_position: TrackPoint | None,
) -> OperationalSector | None:
    if sector is None:
        return None

    levels = [
        position.flight_level
        for position in (entry_position, exit_position)
        if position is not None
    ]
    if not levels:
        return sector

    low, high = min(levels), max(levels)
    tolerance = 1e-6
    relevant = [
        volume for volume in sector.volumes
        if volume.top_level >= low - tolerance
        and volume.bottom_level <= high + tolerance
    ]
    if not relevant:
        return sector
    return OperationalSector(
        name=sector.name,
        volumes=relevant,
        is_collapsed=sector.is_collapsed,
        elementary_sector_names=list(sector.elementary_sector_names),
    )

# ==============================================================================================
# Function: segment_endpoints
# Description: Returns the start and end positions of a trajectory segment.
#
# Inputs:
#   segment : TrajectorySegment
#
# Outputs:
#   return : tuple[TrackPoint, TrackPoint]
# ==============================================================================================
def segment_endpoints(segment: TrajectorySegment) -> tuple[TrackPoint, TrackPoint]:
    return (
        TrackPoint(datetime.combine(segment.date_begin, segment.time_begin),
                   segment.lat_begin, segment.lon_begin, segment.fl_begin),
        TrackPoint(datetime.combine(segment.date_end, segment.time_end),
                   segment.lat_end, segment.lon_end, segment.fl_end),
    )

# ==============================================================================================
# Function: position_at
# Description: Interpolate within an existing SO6 leg; never extrapolate across gaps.
#
# Inputs:
#   trajectory : Trajectory
#   moment : datetime
#
# Outputs:
#   return : TrackPoint | None
# ==============================================================================================
def position_at(trajectory: Trajectory, moment: datetime) -> TrackPoint | None:
    for segment in trajectory.segments:
        beginning, end = segment_endpoints(segment)
        if beginning.moment <= moment <= end.moment:
            span = (end.moment - beginning.moment).total_seconds()
            fraction = (moment - beginning.moment).total_seconds() / span if span else 0.0
            return TrackPoint(
                moment=moment,
                latitude=beginning.latitude + fraction * (end.latitude - beginning.latitude),
                longitude=beginning.longitude + fraction * (end.longitude - beginning.longitude),
                flight_level=beginning.flight_level + fraction * (end.flight_level - beginning.flight_level),
            )
    return None

# ==============================================================================================
# Function: relevant_segments
# Description: Use a local SO6 route excerpt, not an entire continental flight.
#
# Inputs:
#   trajectory : Trajectory
#   entry : Entry
#   padding_minutes : int = 15
#
# Outputs:
#   return : list[TrajectorySegment]
# ==============================================================================================
def relevant_segments(
    trajectory: Trajectory, entry: Entry, padding_minutes: int = 15
) -> list[TrajectorySegment]:
    begin = entry.entry_time - timedelta(minutes=padding_minutes)
    end = entry.exit_time + timedelta(minutes=padding_minutes)
    result = []
    for segment in trajectory.segments:
        p0, p1 = segment_endpoints(segment)
        if p0.moment <= end and p1.moment >= begin:
            result.append(segment)
    return result

# ========================================================================================================
# Function: configuration_changes
# Description: Return COS events that change the operational sectors visible at a given FL. The optional
#              flight_level uses exactly the same half-open vertical rule as Overview
#              (Volume.contains_level). A transition is omitted if the *visible* set of operational
#              sector names is identical before and after it, even if COS changes configuration names or
#              sectors at other flight levels. With flight_level=None the original, unfiltered COS event
#              list is retained for backwards compatibility. Neither Window nor Step modifies COS events:
#              they affect traffic analysis/sampling, whereas events have exact times. COS periods use
#              half-open [start, end); their end includes the source's final minute, as implemented in
#              OpeningPeriod.end.
#
# Inputs:
#   airspace : Airspace
#   day : date
#   centre : str | None = None
#   flight_level : int | None = None
#
# Outputs:
#   return : list[ConfigurationChange]
# ========================================================================================================
def configuration_changes(
    airspace: Airspace,
    day: date,
    centre: str | None = None,
    flight_level: int | None = None,
) -> list[ConfigurationChange]:
    start = datetime.combine(day, datetime.min.time())
    end = start + timedelta(days=1)
    periods_by_centre = defaultdict(list)
    for period in airspace.opening_periods:
        if (centre is None or period.acc_name == centre) and period.start < end and period.end > start:
            periods_by_centre[period.acc_name].append(period)

    visible_by_name: dict[str, bool] = {}

    def visible_sectors(config) -> set[str]:
        if config is None:
            return set()
        if flight_level is None:
            return set(config.sector_names)
        result = set()
        for name in config.sector_names:
            if name not in visible_by_name:
                sector = airspace.operational_sector(name)
                visible_by_name[name] = sector is not None and any(
                    volume.contains_level(flight_level)
                    for volume in sector.volumes
                )
            if visible_by_name[name]:
                result.add(name)
        return result

    events = []
    for acc, periods in periods_by_centre.items():
        moments = sorted({moment for p in periods for moment in (p.start, p.end)
                          if start < moment < end})

        def config_at(moment: datetime):
            for period in periods:
                if period.start <= moment < period.end:
                    return airspace.configurations.get((acc, period.configuration_name))
            return None

        for moment in moments:
            old = config_at(moment - timedelta(microseconds=1))
            new = config_at(moment)
            old_name = old.name if old else None
            new_name = new.name if new else None
            if old_name == new_name:
                continue
            old_sectors = visible_sectors(old)
            new_sectors = visible_sectors(new)
            if flight_level is not None and old_sectors == new_sectors:
                continue
            events.append(ConfigurationChange(
                minute=int((moment - start).total_seconds() // 60),
                centre=acc,
                before=old_name,
                after=new_name,
                added=tuple(sorted(new_sectors - old_sectors)),
                removed=tuple(sorted(old_sectors - new_sectors)),
            ))
    return sorted(events, key=lambda e: (e.minute, e.centre))

# ======================================================================================================
# Function: find_daily_hotspots
# Description: Rank sampled windows by demand/capacity for sectors *active at window start*. The flight
#              level only filters visible sectors (as in Overview): entries at ALL levels are counted.
#              Windows are [start, start+window).
#
# Inputs:
#   airspace : Airspace
#   entry_index : EntryWindowIndex
#   capacity_by_sector : Mapping[str, float]
#   day : date
#   window_minutes : int
#   step_minutes : int
#   centre : str | None = None
#   flight_level : int | None = None
#   limit : int = 100
#
# Outputs:
#   return : list[Hotspot]
# ======================================================================================================
def find_daily_hotspots(
    airspace: Airspace,
    entry_index: EntryWindowIndex,
    capacity_by_sector: Mapping[str, float],
    day: date,
    window_minutes: int,
    step_minutes: int,
    centre: str | None = None,
    flight_level: int | None = None,
    limit: int = 100,
) -> list[Hotspot]:
    if window_minutes <= 0 or step_minutes <= 0:
        raise ValueError("Window and step must be positive")
    day_start = datetime.combine(day, datetime.min.time())
    day_end = day_start + timedelta(days=1)
    active = defaultdict(list)
    for period in airspace.opening_periods:
        if (centre is not None and period.acc_name != centre) or period.start >= day_end or period.end <= day_start:
            continue
        config = airspace.configurations.get((period.acc_name, period.configuration_name))
        if config is None:
            continue
        for name in config.sector_names:
            if capacity_by_sector.get(name, 0) > 0:
                active[name].append((max(day_start, period.start), min(day_end, period.end)))
    if flight_level is not None:
        available = {}
        for name in active:
            sector = airspace.operational_sector(name)
            available[name] = (sector is not None and any(
                volume.contains_level(flight_level) for volume in sector.volumes
            ))
        active = {name: intervals for name, intervals in active.items() if available[name]}
    results = []
    for name, intervals in active.items():
        capacity = scaled_capacity(capacity_by_sector[name], window_minutes)
        if capacity <= 0:
            continue
        for minute in range(0, 1440, step_minutes):
            point = day_start + timedelta(minutes=minute)
            if not any(a <= point < b for a, b in intervals):
                continue
            end = point + timedelta(minutes=window_minutes)
            count = entry_index.count(name, point, end)
            if count:
                results.append(Hotspot(name, point, end, count, capacity))
    results.sort(key=lambda h: (-h.utilisation, -h.excess, -h.entries, h.start, h.sector))
    return results[:limit]