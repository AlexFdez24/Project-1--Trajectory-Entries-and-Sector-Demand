"""OpenStreetMap raster basemap configuration shared by the 2D and 3D maps.

Only request tiles currently needed to display the map.  Qt's disk cache obeys
HTTP expiration headers and avoids downloading the same tiles on every run.
"""

from pathlib import Path

from PySide6.QtCore import QStandardPaths, QUrl
from PySide6.QtNetwork import QNetworkDiskCache, QNetworkRequest


OSM_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
OSM_USER_AGENT = b"PGTA-P1-Trajectory-Entries-Sector-Demand/1.0"
OSM_ATTRIBUTION = (
    '<a href="https://www.openstreetmap.org/copyright" '
    'style="color:#314d70; text-decoration:none;">'
    '\u00a9 OpenStreetMap contributors</a>'
)
OSM_ATTRIBUTION_STYLE = (
    "QLabel { background-color: rgba(255, 255, 255, 235); "
    "color: #314d70; border: 1px solid #d3dfec; "
    "border-radius: 3px; padding: 2px 5px; font-size: 10px; }"
)


def osm_tile_request(zoom: int, x: int, y: int) -> QNetworkRequest:
    """Identifiable HTTPS requests with normal, cache-aware Qt behaviour."""
    request = QNetworkRequest(QUrl(OSM_TILE_URL.format(z=zoom, x=x, y=y)))
    request.setRawHeader(b"User-Agent", OSM_USER_AGENT)
    # PreferNetwork uses fresh cached responses and checks expired ones with
    # the server; unlike AlwaysCache it can update maps normally.
    request.setAttribute(
        QNetworkRequest.Attribute.CacheLoadControlAttribute,
        QNetworkRequest.CacheLoadControl.PreferNetwork,
    )
    request.setAttribute(QNetworkRequest.Attribute.CacheSaveControlAttribute, True)
    return request


def enable_osm_disk_cache(manager, subdirectory: str) -> QNetworkDiskCache | None:
    """Persistent cache: reuses tiles between program launches, not just frames."""
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)
    if not base:
        base = str(Path.home() / ".cache" / "PGTA-P1")
    folder = Path(base) / "openstreetmap" / subdirectory
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        # A read-only user profile should not prevent the map from opening.
        return None
    cache = QNetworkDiskCache(manager)
    cache.setCacheDirectory(str(folder))
    cache.setMaximumCacheSize(256 * 1024 * 1024)
    manager.setCache(cache)
    return cache
