"""Unit tests for the fuel-stop optimizer and route geometry.

These run fully offline (no external API calls) and verify the core algorithm.
"""
from django.test import TestCase

from routing.services.geometry import (
    cumulative_miles,
    haversine_miles,
    project_point_to_polyline,
)
from routing.services.optimizer import Candidate, plan_fuel_stops


class OptimizerTests(TestCase):
    MPG = 10.0
    RANGE = 500.0

    def _plan(self, stations, total):
        cands = [Candidate(along_miles=a, price=p) for a, p in stations]
        return plan_fuel_stops(cands, total, self.RANGE, self.MPG)

    def test_total_gallons_equals_distance_over_mpg(self):
        # Whatever the prices, total fuel must cover the whole trip.
        plan = self._plan([(50, 3.0), (300, 3.5), (550, 2.9), (800, 3.1)], 1000)
        self.assertTrue(plan.feasible)
        self.assertAlmostEqual(plan.total_gallons, 1000 / self.MPG, places=2)

    def test_prefers_cheaper_station_within_range(self):
        # Two stations both reachable for the whole short trip; the cheaper one
        # should carry essentially all the fuel.
        plan = self._plan([(10, 3.50), (20, 2.50)], 200)
        self.assertTrue(plan.feasible)
        by_price = {round(s.candidate.price, 2): s.gallons for s in plan.stops}
        self.assertGreater(by_price.get(2.50, 0), by_price.get(3.50, 0))

    def test_buy_just_enough_before_cheaper_station(self):
        # Expensive first, cheap second within range: buy minimum at the first
        # (only enough to reach the second), the rest at the cheap one.
        plan = self._plan([(0, 4.00), (100, 2.00)], 400)
        self.assertTrue(plan.feasible)
        # Trip needs 40 gal. First station only covers the 100-mile gap = 10 gal.
        first = next(s for s in plan.stops if round(s.candidate.price, 2) == 4.00)
        self.assertAlmostEqual(first.gallons, 10.0, places=1)
        self.assertAlmostEqual(plan.total_gallons, 40.0, places=2)

    def test_multiple_stops_required_for_long_route(self):
        # 1200 miles with a 500-mile range needs at least two refuels.
        stations = [(i, 3.0) for i in range(0, 1200, 100)]
        plan = self._plan(stations, 1200)
        self.assertTrue(plan.feasible)
        self.assertGreaterEqual(len(plan.stops), 2)

    def test_infeasible_when_gap_exceeds_range(self):
        # 600-mile gap between stations exceeds the 500-mile range.
        plan = self._plan([(0, 3.0), (600, 3.0)], 700)
        self.assertFalse(plan.feasible)

    def test_no_stations(self):
        plan = self._plan([], 300)
        self.assertFalse(plan.feasible)

    def test_optimal_cost_matches_brute_force(self):
        stations = [(0, 3.2), (120, 2.8), (250, 3.5), (400, 2.6), (600, 3.0)]
        total = 800
        plan = self._plan(stations, total)
        self.assertTrue(plan.feasible)
        self.assertAlmostEqual(plan.total_cost,
                               self._brute_force(stations, total), places=2)

    def _brute_force(self, stations, total):
        """Reference DP: minimum cost to buy fuel mile-by-mile.

        For each mile, the cheapest eligible station is the cheapest one in the
        preceding `RANGE` miles (fuel carried forward).  Pre-first-station miles
        are billed at the first station's price (matching the optimizer's
        documented start assumption).
        """
        import bisect
        positions = [s[0] for s in stations]
        prices = [s[1] for s in stations]
        cost = 0.0
        step = 1.0
        mile = step / 2
        while mile < total:
            hi = bisect.bisect_right(positions, mile) - 1
            best = None
            i = hi
            while i >= 0 and positions[i] >= mile - self.RANGE:
                best = prices[i] if best is None else min(best, prices[i])
                i -= 1
            if best is None:  # before first station
                best = prices[0]
            cost += (step / self.MPG) * best
            mile += step
        return cost


class GeometryTests(TestCase):
    def test_haversine_known_distance(self):
        # NYC -> LA is ~2450 miles as the crow flies.
        d = haversine_miles(40.7128, -74.0060, 34.0522, -118.2437)
        self.assertTrue(2400 < d < 2500, d)

    def test_projection_onto_route(self):
        # Straight horizontal route; a point just north of the midpoint should
        # project to mid-route with a small perpendicular distance.
        pts = [(40.0, -100.0), (40.0, -90.0)]
        cum = cumulative_miles(pts)
        perp, along = project_point_to_polyline(40.1, -95.0, pts, cum)
        self.assertLess(perp, 10)
        self.assertTrue(0.3 * cum[-1] < along < 0.7 * cum[-1])
