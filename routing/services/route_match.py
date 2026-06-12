from django.conf import settings

from routing.models import FuelStation
from routing.services import geometry
from routing.services.optimizer import Candidate

MATCH_SPACING_MILES = 1.0
DEDUPE_BUCKET_MILES = 1.0


def stations_near_route(points, cum, buffer_miles=None):
    if buffer_miles is None:
        buffer_miles = settings.ROUTE_BUFFER_MILES

    min_lat, max_lat, min_lon, max_lon = geometry.bounding_box(points, buffer_miles)
    nearby = FuelStation.objects.filter(
        lat__gte=min_lat, lat__lte=max_lat,
        lon__gte=min_lon, lon__lte=max_lon,
    ).only("id", "name", "city", "state", "address", "retail_price", "lat", "lon")

    route_points, route_cum = geometry.simplify_by_spacing(points, cum, MATCH_SPACING_MILES)

    candidates = []
    for station in nearby.iterator():
        perp, along = geometry.project_point_to_polyline(
            station.lat, station.lon, route_points, route_cum
        )
        if perp <= buffer_miles:
            candidates.append(Candidate(
                along_miles=along,
                price=station.retail_price,
                station=station,
                detour_miles=perp,
            ))

    return _cheapest_per_bucket(candidates)


def _cheapest_per_bucket(candidates):
    best = {}
    for candidate in candidates:
        bucket = round(candidate.along_miles / DEDUPE_BUCKET_MILES)
        if bucket not in best or candidate.price < best[bucket].price:
            best[bucket] = candidate
    return sorted(best.values(), key=lambda c: c.along_miles)
