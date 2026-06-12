from dataclasses import dataclass

from django.conf import settings

from routing.services import clients, geometry
from routing.services.optimizer import FuelPlan, plan_fuel_stops
from routing.services.route_match import stations_near_route


class PlannerError(Exception):
    pass


@dataclass
class RouteResult:
    start: dict
    finish: dict
    distance_miles: float
    duration_hours: float
    points: list
    plan: FuelPlan


def plan_route(start_text, finish_text):
    if not start_text or not finish_text:
        raise PlannerError("Both 'start' and 'finish' locations are required.")

    try:
        start_lat, start_lon, start_label = clients.geocode(start_text)
        finish_lat, finish_lon, finish_label = clients.geocode(finish_text)
    except clients.ExternalServiceError as exc:
        raise PlannerError(str(exc))

    endpoints = (((start_lat, start_lon), "start"), ((finish_lat, finish_lon), "finish"))
    for (lat, lon), label in endpoints:
        if not clients.in_usa(lat, lon):
            raise PlannerError(
                f"The {label} location appears to be outside the continental USA."
            )

    try:
        driving = clients.route((start_lat, start_lon), (finish_lat, finish_lon))
    except clients.ExternalServiceError as exc:
        raise PlannerError(str(exc))

    points = driving["points"]
    total_miles = driving["distance_miles"]
    cum = geometry.cumulative_miles(points)

    candidates = stations_near_route(points, cum)
    plan = plan_fuel_stops(
        candidates,
        total_miles=total_miles,
        max_range=settings.VEHICLE_MAX_RANGE_MILES,
        mpg=settings.VEHICLE_MILES_PER_GALLON,
    )

    return RouteResult(
        start={"query": start_text, "label": start_label, "lat": start_lat, "lon": start_lon},
        finish={"query": finish_text, "label": finish_label, "lat": finish_lat, "lon": finish_lon},
        distance_miles=total_miles,
        duration_hours=driving["duration_s"] / 3600.0,
        points=points,
        plan=plan,
    )


def result_to_dict(result):
    stops = []
    for stop in result.plan.stops:
        station = stop.candidate.station
        stops.append({
            "name": getattr(station, "name", None),
            "address": getattr(station, "address", None),
            "city": getattr(station, "city", None),
            "state": getattr(station, "state", None),
            "price_per_gallon": round(stop.candidate.price, 4),
            "lat": getattr(station, "lat", None),
            "lon": getattr(station, "lon", None),
            "distance_from_start_miles": round(stop.candidate.along_miles, 1),
            "detour_from_route_miles": round(stop.candidate.detour_miles, 2),
            "gallons_purchased": round(stop.gallons, 2),
            "cost_usd": round(stop.cost, 2),
        })

    return {
        "start": result.start,
        "finish": result.finish,
        "route": {
            "total_distance_miles": round(result.distance_miles, 1),
            "estimated_drive_time_hours": round(result.duration_hours, 2),
            "geojson": {
                "type": "LineString",
                "coordinates": [[lon, lat] for lat, lon in result.points],
            },
        },
        "vehicle": {
            "max_range_miles": settings.VEHICLE_MAX_RANGE_MILES,
            "miles_per_gallon": settings.VEHICLE_MILES_PER_GALLON,
        },
        "fuel_plan": {
            "feasible": result.plan.feasible,
            "message": result.plan.message,
            "number_of_stops": len(stops),
            "total_gallons": round(result.plan.total_gallons, 2),
            "total_fuel_cost_usd": round(result.plan.total_cost, 2),
            "stops": stops,
        },
        "map_url": (
            f"/api/route/map/?start={result.start['query']}&finish={result.finish['query']}"
        ),
    }
