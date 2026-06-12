"""Pure geometric helpers (no external dependencies)."""
from __future__ import annotations

import math
from typing import List, Tuple

EARTH_RADIUS_MILES = 3958.7613


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two lat/lon points, in miles."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = (math.sin(dphi / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2)
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


# A local equirectangular projection is accurate enough for point-to-segment
# math over the few-mile distances we care about, and is far cheaper than
# repeated haversine calls.  We scale degrees to miles around a reference lat.
def _to_xy(lat: float, lon: float, ref_lat: float) -> Tuple[float, float]:
    miles_per_deg_lat = 69.0
    miles_per_deg_lon = 69.0 * math.cos(math.radians(ref_lat))
    return lon * miles_per_deg_lon, lat * miles_per_deg_lat


def cumulative_miles(points: List[Tuple[float, float]]) -> List[float]:
    """Cumulative along-route distance (miles) at each (lat, lon) vertex."""
    cum = [0.0]
    for (la1, lo1), (la2, lo2) in zip(points, points[1:]):
        cum.append(cum[-1] + haversine_miles(la1, lo1, la2, lo2))
    return cum


def project_point_to_polyline(
    lat: float,
    lon: float,
    points: List[Tuple[float, float]],
    cum: List[float],
) -> Tuple[float, float]:
    """Project a point onto a polyline.

    Returns ``(perp_distance_miles, along_miles)`` where ``perp_distance_miles``
    is the shortest distance from the point to the route and ``along_miles`` is
    how far along the route the closest point sits.
    """
    ref_lat = lat
    px, py = _to_xy(lat, lon, ref_lat)
    best_perp = float("inf")
    best_along = 0.0
    for i in range(len(points) - 1):
        la1, lo1 = points[i]
        la2, lo2 = points[i + 1]
        ax, ay = _to_xy(la1, lo1, ref_lat)
        bx, by = _to_xy(la2, lo2, ref_lat)
        dx, dy = bx - ax, by - ay
        seg_len2 = dx * dx + dy * dy
        if seg_len2 == 0.0:
            t = 0.0
        else:
            t = ((px - ax) * dx + (py - ay) * dy) / seg_len2
            t = max(0.0, min(1.0, t))
        cx, cy = ax + t * dx, ay + t * dy
        perp = math.hypot(px - cx, py - cy)
        if perp < best_perp:
            best_perp = perp
            seg_len = math.sqrt(seg_len2)
            best_along = cum[i] + t * seg_len
    return best_perp, best_along


def bounding_box(points: List[Tuple[float, float]], pad_miles: float):
    """Lat/lon bounding box of a polyline, padded outwards by ``pad_miles``."""
    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    min_lat, max_lat = min(lats), max(lats)
    min_lon, max_lon = min(lons), max(lons)
    pad_lat = pad_miles / 69.0
    mid_lat = (min_lat + max_lat) / 2
    pad_lon = pad_miles / (69.0 * max(math.cos(math.radians(mid_lat)), 0.01))
    return (min_lat - pad_lat, max_lat + pad_lat,
            min_lon - pad_lon, max_lon + pad_lon)


def simplify_by_spacing(
    points: List[Tuple[float, float]],
    cum: List[float],
    spacing_miles: float,
) -> Tuple[List[Tuple[float, float]], List[float]]:
    """Down-sample a dense polyline to roughly one vertex per ``spacing_miles``.

    Always keeps the first and last vertex.  Keeps station-matching fast on
    cross-country routes that can carry tens of thousands of vertices.
    """
    if not points:
        return points, cum
    kept_pts = [points[0]]
    kept_cum = [cum[0]]
    last = cum[0]
    for p, c in zip(points[1:-1], cum[1:-1]):
        if c - last >= spacing_miles:
            kept_pts.append(p)
            kept_cum.append(c)
            last = c
    kept_pts.append(points[-1])
    kept_cum.append(cum[-1])
    return kept_pts, kept_cum
