from dataclasses import dataclass, field


@dataclass
class Candidate:
    along_miles: float
    price: float
    station: object = None
    detour_miles: float = 0.0


@dataclass
class Stop:
    candidate: Candidate
    gallons: float
    cost: float


@dataclass
class FuelPlan:
    feasible: bool
    stops: list[Stop] = field(default_factory=list)
    total_cost: float = 0.0
    total_gallons: float = 0.0
    message: str = ""


def plan_fuel_stops(candidates, total_miles, max_range, mpg):
    stations = sorted(
        (c for c in candidates if 0.0 <= c.along_miles <= total_miles),
        key=lambda c: c.along_miles,
    )

    if total_miles <= 1e-6:
        return FuelPlan(True, message="Start and destination are the same point.")

    if not stations:
        return FuelPlan(False, message="No fuel stations found near the route.")

    reached = 0.0
    for station in stations:
        if station.along_miles - reached > max_range + 1e-6:
            return FuelPlan(False, message=(
                f"No fuel station within range ({max_range:.0f} mi) between "
                f"mile {reached:.0f} and mile {station.along_miles:.0f}."
            ))
        reached = station.along_miles

    final_leg = total_miles - reached
    if final_leg > max_range + 1e-6:
        return FuelPlan(False, message=(
            f"Final stretch to the destination ({final_leg:.0f} mi) "
            f"exceeds the vehicle range of {max_range:.0f} mi."
        ))

    destination = Candidate(along_miles=total_miles, price=0.0)
    nodes = stations + [destination]

    stops = []
    total_cost = 0.0
    total_gallons = 0.0

    first = stations[0]
    if first.along_miles > 0:
        gallons = first.along_miles / mpg
        total_gallons += gallons
        total_cost += gallons * first.price
        stops.append(Stop(first, gallons, gallons * first.price))

    tank = 0.0
    for i, current in enumerate(stations):
        reach = current.along_miles + max_range

        cheaper = None
        for node in nodes[i + 1:]:
            if node.along_miles > reach + 1e-6:
                break
            if node.price < current.price:
                cheaper = node
                break

        if cheaper is not None:
            buy_range = max(0.0, (cheaper.along_miles - current.along_miles) - tank)
        else:
            reachable = min(max_range, total_miles - current.along_miles)
            buy_range = max(0.0, reachable - tank)

        if buy_range > 1e-9:
            gallons = buy_range / mpg
            cost = gallons * current.price
            total_gallons += gallons
            total_cost += cost
            tank += buy_range
            if stops and stops[-1].candidate is current:
                stops[-1].gallons += gallons
                stops[-1].cost += cost
            else:
                stops.append(Stop(current, gallons, cost))

        if i + 1 < len(stations):
            tank -= stations[i + 1].along_miles - current.along_miles
            if tank < -1e-6:
                return FuelPlan(False, message="Ran out of fuel mid-route.")

    return FuelPlan(
        feasible=True,
        stops=[s for s in stops if s.gallons > 1e-9],
        total_cost=total_cost,
        total_gallons=total_gallons,
        message="ok",
    )
