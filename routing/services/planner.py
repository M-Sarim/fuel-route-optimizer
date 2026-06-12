"""Orchestrates a full request: geocode -> route -> match stations -> optimise."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

from django.conf import settings

from routing.services import clients, geometry
from routing.services.optimizer import FuelPlan, plan_fuel_stops
from routing.services.route_match import stations_near_route


class PlannerError(Exception):
    """User-facing error (bad input, no route, out of country, ...)."""


@dataclass
class RouteResult:
    start: dict
    finish: dict
    distance_miles: float
    duration_hours: float
    points: List[Tuple[float, float]]
    plan: FuelPlan


def plan_route(start_text: str, finish_text: str) -> RouteResult:
    if not start_text or not finish_text:
        raise PlannerError("Both 'start' and 'finish' locations are required.")

    try:
        s_lat, s_lon, s_label = clients.geocode(start_text)
        f_lat, f_lon, f_label = clients.geocode(finish_text)
    except clients.ExternalServiceError as exc:
        raise PlannerError(str(exc))

    for (lat, lon), what in (((s_lat, s_lon), "start"), ((f_lat, f_lon), "finish")):
        if not clients.in_usa(lat, lon):
            raise PlannerError(
                f"The {what} location appears to be outside the continental USA."
            )

    try:
        r = clients.route((s_lat, s_lon), (f_lat, f_lon))
    except clients.ExternalServiceError as exc:
        raise PlannerError(str(exc))

    points = r["points"]
    cum = geometry.cumulative_miles(points)
    total_miles = r["distance_miles"]

    candidates = stations_near_route(points, cum)
    plan = plan_fuel_stops(
        candidates,
        total_miles=total_miles,
        max_range=settings.VEHICLE_MAX_RANGE_MILES,
        mpg=settings.VEHICLE_MILES_PER_GALLON,
    )

    return RouteResult(
        start={"query": start_text, "label": s_label, "lat": s_lat, "lon": s_lon},
        finish={"query": finish_text, "label": f_label, "lat": f_lat, "lon": f_lon},
        distance_miles=total_miles,
        duration_hours=r["duration_s"] / 3600.0,
        points=points,
        plan=plan,
    )


def result_to_dict(res: RouteResult) -> dict:
    """Serialise a RouteResult into the JSON API payload."""
    stops = []
    for s in res.plan.stops:
        st = s.candidate.station
        stops.append({
            "name": getattr(st, "name", None),
            "address": getattr(st, "address", None),
            "city": getattr(st, "city", None),
            "state": getattr(st, "state", None),
            "price_per_gallon": round(s.candidate.price, 4),
            "lat": getattr(st, "lat", None),
            "lon": getattr(st, "lon", None),
            "distance_from_start_miles": round(s.candidate.along_miles, 1),
            "detour_from_route_miles": round(s.candidate.detour_miles, 2),
            "gallons_purchased": round(s.gallons, 2),
            "cost_usd": round(s.cost, 2),
        })

    return {
        "start": res.start,
        "finish": res.finish,
        "route": {
            "total_distance_miles": round(res.distance_miles, 1),
            "estimated_drive_time_hours": round(res.duration_hours, 2),
            # GeoJSON LineString ([lon, lat]) — ready to drop on any map.
            "geojson": {
                "type": "LineString",
                "coordinates": [[lon, lat] for lat, lon in res.points],
            },
        },
        "vehicle": {
            "max_range_miles": settings.VEHICLE_MAX_RANGE_MILES,
            "miles_per_gallon": settings.VEHICLE_MILES_PER_GALLON,
        },
        "fuel_plan": {
            "feasible": res.plan.feasible,
            "message": res.plan.message,
            "number_of_stops": len(stops),
            "total_gallons": round(res.plan.total_gallons, 2),
            "total_fuel_cost_usd": round(res.plan.total_cost, 2),
            "stops": stops,
        },
        "map_url": (
            f"/api/route/map/?start={res.start['query']}&finish={res.finish['query']}"
        ),
    }
