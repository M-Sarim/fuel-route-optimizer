"""Cost-optimal fuel-stop planning along a route.

Problem
-------
A vehicle travels ``total_miles`` from origin to destination.  It has a maximum
range of ``max_range`` miles and gets ``mpg`` miles per gallon (so a full tank
holds ``max_range / mpg`` gallons).  Along the way it passes a set of fuel
stations, each at a known *along-route* distance and price ($/gallon).  We want
to choose where to buy fuel so the **total fuel cost is minimised** while never
running dry (no leg longer than ``max_range``).

Algorithm
---------
This is the classic "gas-station" minimum-cost refuelling problem.  The optimal
strategy is a greedy look-ahead, evaluated at every station:

  * If a **cheaper** station is reachable within the current tank's range, buy
    *just enough* here to coast to it (don't pay this higher price for more than
    you must).
  * Otherwise this is the cheapest fuel in reach, so **fill up** (capped at what
    the rest of the trip needs) and roll on to re-evaluate at the next station.

Fuel consumed before the first station is billed at the first station's price
(we assume the tank is filled at the first stop, which must lie within range of
the origin).  This makes the reported gallons equal exactly
``total_miles / mpg`` — the whole trip's fuel — matching the assignment's
"total money spent on fuel assuming 10 mpg".
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Candidate:
    """A fuel station available along the route."""
    along_miles: float
    price: float
    station: object = None          # the FuelStation (or any payload)
    detour_miles: float = 0.0       # distance off the route line


@dataclass
class Stop:
    candidate: Candidate
    gallons: float
    cost: float


@dataclass
class FuelPlan:
    feasible: bool
    stops: List[Stop] = field(default_factory=list)
    total_cost: float = 0.0
    total_gallons: float = 0.0
    message: str = ""


def plan_fuel_stops(
    candidates: List[Candidate],
    total_miles: float,
    max_range: float,
    mpg: float,
) -> FuelPlan:
    """Return the minimum-cost fuel plan, or an infeasible result with a reason."""
    # Keep one (cheapest) candidate per along-distance and sort by position.
    stations = sorted(candidates, key=lambda c: c.along_miles)
    stations = [s for s in stations if 0.0 <= s.along_miles <= total_miles]

    if total_miles <= 1e-6:
        return FuelPlan(True, message="Start and destination are the same point.")

    if not stations:
        return FuelPlan(
            False, message="No fuel stations found near the route."
        )

    # --- feasibility: no leg (origin->first, station->station, last->dest) may
    # exceed the vehicle's range. ---
    prev = 0.0
    for s in stations:
        if s.along_miles - prev > max_range + 1e-6:
            return FuelPlan(False, message=(
                f"No fuel station within range ({max_range:.0f} mi) between "
                f"mile {prev:.0f} and mile {s.along_miles:.0f}."
            ))
        prev = s.along_miles
    if total_miles - prev > max_range + 1e-6:
        return FuelPlan(False, message=(
            f"Final stretch to the destination ({total_miles - prev:.0f} mi) "
            f"exceeds the vehicle range of {max_range:.0f} mi."
        ))

    # Virtual terminal at the destination, price 0 so "reaching the end" always
    # looks cheaper than buying more fuel than necessary.
    terminal = Candidate(along_miles=total_miles, price=0.0)
    nodes = stations + [terminal]

    total_cost = 0.0
    total_gallons = 0.0
    stops: List[Stop] = []

    # Fuel burned reaching the first station, billed at that station's price.
    first = stations[0]
    if first.along_miles > 0:
        g = first.along_miles / mpg
        total_gallons += g
        total_cost += g * first.price
        stops.append(Stop(first, g, g * first.price))

    tank = 0.0  # miles of range currently in the tank, measured at `pos`
    for idx in range(len(stations)):
        cur = stations[idx]
        reach = cur.along_miles + max_range

        # Find the first strictly-cheaper node reachable on a full tank.
        cheaper: Optional[Candidate] = None
        j = idx + 1
        while j < len(nodes) and nodes[j].along_miles <= reach + 1e-6:
            if nodes[j].price < cur.price:
                cheaper = nodes[j]
                break
            j += 1

        if cheaper is not None:
            need = (cheaper.along_miles - cur.along_miles) - tank
            buy_range = max(0.0, need)
        else:
            useful = min(max_range, total_miles - cur.along_miles)
            buy_range = max(0.0, useful - tank)

        if buy_range > 1e-9:
            gallons = buy_range / mpg
            cost = gallons * cur.price
            total_gallons += gallons
            total_cost += cost
            tank += buy_range
            # Merge with the pre-first-station entry if it was the same station.
            if stops and stops[-1].candidate is cur:
                stops[-1].gallons += gallons
                stops[-1].cost += cost
            else:
                stops.append(Stop(cur, gallons, cost))

        # Drive to the next station; consume fuel.
        if idx + 1 < len(stations):
            tank -= (stations[idx + 1].along_miles - cur.along_miles)
            if tank < -1e-6:
                # Shouldn't happen given the feasibility pass above.
                return FuelPlan(False, message="Ran out of fuel mid-route.")

    # Keep only stops where fuel was actually purchased.
    stops = [s for s in stops if s.gallons > 1e-9]
    return FuelPlan(
        feasible=True,
        stops=stops,
        total_cost=total_cost,
        total_gallons=total_gallons,
        message="ok",
    )
