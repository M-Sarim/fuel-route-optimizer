"""Find fuel stations that lie near a route and project them onto it."""
from __future__ import annotations

from typing import List, Tuple

from django.conf import settings

from routing.models import FuelStation
from routing.services import geometry
from routing.services.optimizer import Candidate

# Down-sample the (often very dense) OSRM polyline to ~1 vertex/mile before
# projecting stations onto it — accurate enough at a few-mile buffer, far faster.
_MATCH_SPACING_MILES = 1.0


def stations_near_route(
    points: List[Tuple[float, float]],
    cum: List[float],
    buffer_miles: float = None,
) -> List[Candidate]:
    """Return stations within ``buffer_miles`` of the route as optimizer Candidates.

    Strategy:
      1. Bounding-box prefilter in the DB (uses the (lat, lon) index).
      2. Project each surviving station onto a simplified polyline; keep those
         whose perpendicular distance is within the buffer.
      3. Collapse near-identical along-route positions to the cheapest station,
         so the optimizer isn't biased by clusters of stops at one interchange.
    """
    if buffer_miles is None:
        buffer_miles = settings.ROUTE_BUFFER_MILES

    min_lat, max_lat, min_lon, max_lon = geometry.bounding_box(points, buffer_miles)
    qs = FuelStation.objects.filter(
        lat__gte=min_lat, lat__lte=max_lat,
        lon__gte=min_lon, lon__lte=max_lon,
    ).only("id", "name", "city", "state", "address", "retail_price", "lat", "lon")

    simp_pts, simp_cum = geometry.simplify_by_spacing(points, cum, _MATCH_SPACING_MILES)

    candidates: List[Candidate] = []
    for st in qs.iterator():
        perp, along = geometry.project_point_to_polyline(
            st.lat, st.lon, simp_pts, simp_cum
        )
        if perp <= buffer_miles:
            candidates.append(Candidate(
                along_miles=along,
                price=st.retail_price,
                station=st,
                detour_miles=perp,
            ))

    return _dedupe_by_position(candidates)


def _dedupe_by_position(
    candidates: List[Candidate], bucket_miles: float = 1.0
) -> List[Candidate]:
    """Within each ~1-mile bucket keep only the cheapest station."""
    best: dict = {}
    for c in candidates:
        key = round(c.along_miles / bucket_miles)
        cur = best.get(key)
        if cur is None or c.price < cur.price:
            best[key] = c
    return sorted(best.values(), key=lambda c: c.along_miles)
