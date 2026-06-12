"""Thin clients for the free, key-less external services we rely on:

* **OSRM** (``router.project-osrm.org``) for driving routes + geometry.
* **Nominatim** (OpenStreetMap) for geocoding the user's start/finish text.

Both are free and require no API key.  We keep external calls to a minimum:
one routing call and (at most) one geocoding call per endpoint per request.
"""
from __future__ import annotations

import re
from typing import List, Tuple

import requests
from django.conf import settings


class ExternalServiceError(Exception):
    """Raised when an upstream routing/geocoding service fails."""


_LATLON_RE = re.compile(
    r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$"
)

# Rough continental-US bounding box, used to reject obviously-out-of-country
# coordinates (the assignment is USA-only).
US_BOUNDS = {"min_lat": 24.0, "max_lat": 49.5, "min_lon": -125.0, "max_lon": -66.0}


def in_usa(lat: float, lon: float) -> bool:
    return (US_BOUNDS["min_lat"] <= lat <= US_BOUNDS["max_lat"]
            and US_BOUNDS["min_lon"] <= lon <= US_BOUNDS["max_lon"])


def geocode(location: str) -> Tuple[float, float, str]:
    """Resolve a free-text location (or ``"lat,lon"``) to ``(lat, lon, label)``.

    Accepts a literal ``"lat,lon"`` pair to avoid an unnecessary network call.
    Otherwise queries Nominatim, biased to the United States.
    """
    m = _LATLON_RE.match(location or "")
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        return lat, lon, f"{lat:.5f},{lon:.5f}"

    url = f"{settings.NOMINATIM_BASE_URL}/search"
    params = {
        "q": location,
        "format": "json",
        "limit": 1,
        "countrycodes": "us",
        "addressdetails": 0,
    }
    try:
        resp = requests.get(
            url, params=params,
            headers={"User-Agent": settings.HTTP_USER_AGENT}, timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise ExternalServiceError(f"Geocoding failed for '{location}': {exc}")

    if not data:
        raise ExternalServiceError(f"Could not geocode location: '{location}'")
    top = data[0]
    return float(top["lat"]), float(top["lon"]), top.get("display_name", location)


def route(start: Tuple[float, float], end: Tuple[float, float]) -> dict:
    """Fetch a driving route from OSRM.

    Returns ``{"distance_miles": float, "duration_s": float,
    "points": [(lat, lon), ...]}``.  A single upstream call.
    """
    (s_lat, s_lon), (e_lat, e_lon) = start, end
    coords = f"{s_lon},{s_lat};{e_lon},{e_lat}"
    url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{coords}"
    params = {"overview": "full", "geometries": "geojson", "annotations": "false"}
    try:
        resp = requests.get(
            url, params=params,
            headers={"User-Agent": settings.HTTP_USER_AGENT}, timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise ExternalServiceError(f"Routing request failed: {exc}")

    if data.get("code") != "Ok" or not data.get("routes"):
        raise ExternalServiceError(
            f"No route found between the given points (OSRM: {data.get('code')})."
        )
    best = data["routes"][0]
    # GeoJSON coordinates are [lon, lat]; flip to (lat, lon).
    points: List[Tuple[float, float]] = [
        (lat, lon) for lon, lat in best["geometry"]["coordinates"]
    ]
    return {
        "distance_miles": best["distance"] / 1609.344,
        "duration_s": best["duration"],
        "points": points,
    }
