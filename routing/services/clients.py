import re

import requests
from django.conf import settings


class ExternalServiceError(Exception):
    pass


LATLON_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")

US_BOUNDS = {"min_lat": 24.0, "max_lat": 49.5, "min_lon": -125.0, "max_lon": -66.0}


def in_usa(lat, lon):
    return (US_BOUNDS["min_lat"] <= lat <= US_BOUNDS["max_lat"]
            and US_BOUNDS["min_lon"] <= lon <= US_BOUNDS["max_lon"])


def geocode(location):
    match = LATLON_RE.match(location or "")
    if match:
        lat, lon = float(match.group(1)), float(match.group(2))
        return lat, lon, f"{lat:.5f},{lon:.5f}"

    try:
        resp = requests.get(
            f"{settings.NOMINATIM_BASE_URL}/search",
            params={
                "q": location,
                "format": "json",
                "limit": 1,
                "countrycodes": "us",
                "addressdetails": 0,
            },
            headers={"User-Agent": settings.HTTP_USER_AGENT},
            timeout=15,
        )
        resp.raise_for_status()
        results = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise ExternalServiceError(f"Geocoding failed for '{location}': {exc}")

    if not results:
        raise ExternalServiceError(f"Could not geocode location: '{location}'")
    top = results[0]
    return float(top["lat"]), float(top["lon"]), top.get("display_name", location)


def route(start, end):
    (start_lat, start_lon), (end_lat, end_lon) = start, end
    coords = f"{start_lon},{start_lat};{end_lon},{end_lat}"
    try:
        resp = requests.get(
            f"{settings.OSRM_BASE_URL}/route/v1/driving/{coords}",
            params={"overview": "full", "geometries": "geojson", "annotations": "false"},
            headers={"User-Agent": settings.HTTP_USER_AGENT},
            timeout=30,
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
    points = [(lat, lon) for lon, lat in best["geometry"]["coordinates"]]
    return {
        "distance_miles": best["distance"] / 1609.344,
        "duration_s": best["duration"],
        "points": points,
    }
