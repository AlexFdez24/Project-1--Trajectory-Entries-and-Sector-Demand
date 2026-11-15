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

# ==============================================================================================
# Function: osm_tile_request
# Description: Identifiable HTTPS requests with normal, cache-aware Qt behaviour.
#
# Inputs:
#   zoom                  : Input value [int].
#   x                     : Input value [int].
#   y                     : Input value [int].
#
# Outputs:
#   return                : QNetworkRequest.
# ==============================================================================================
def osm_tile_request(zoom: int, x: int, y: int) -> QNetworkRequest:
    request = QNetworkRequest(QUrl(OSM_TILE_URL.format(z=zoom, x=x, y=y)))
    request.setRawHeader(b"User-Agent", OSM_USER_AGENT)
    request.setAttribute(
        QNetworkRequest.Attribute.CacheLoadControlAttribute,
        QNetworkRequest.CacheLoadControl.PreferNetwork,
    )
    request.setAttribute(QNetworkRequest.Attribute.CacheSaveControlAttribute, True)
    return request

# ==============================================================================================
# Function: enable_osm_disk_cache
# Description: Persistent cache: reuses tiles between program launches, not just frames.
#
# Inputs:
#   manager               : Input value [unspecified].
#   subdirectory          : Input value [str].
#
# Outputs:
#   return                : QNetworkDiskCache | None.
# ==============================================================================================
def enable_osm_disk_cache(manager, subdirectory: str) -> QNetworkDiskCache | None:
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)
    if not base:
        base = str(Path.home() / ".cache" / "PGTA-P1")
    folder = Path(base) / "openstreetmap" / subdirectory
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    cache = QNetworkDiskCache(manager)
    cache.setCacheDirectory(str(folder))
    cache.setMaximumCacheSize(256 * 1024 * 1024)
    manager.setCache(cache)
    return cache