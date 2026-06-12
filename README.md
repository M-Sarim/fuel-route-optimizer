# Fuel-Optimal Route API

A Django REST API that, given a **start** and **finish** within the USA, returns:

- a **map** of the driving route,
- the **cost-optimal fuel stops** along the way (cheapest possible fuel, drawn
  from the supplied truck-stop price list), and
- the **total money spent on fuel**,

for a vehicle with a **maximum range of 500 miles** that gets **10 miles per
gallon**. Long trips produce multiple fuel stops as needed.

All external services used are **free and key-less**:

| Need | Service |
|------|---------|
| Geocoding start/finish text | [Nominatim](https://nominatim.openstreetmap.org) (OpenStreetMap) |
| Driving route + geometry | [OSRM](http://project-osrm.org) public demo server |
| Interactive map rendering | [folium](https://python-visualization.github.io/folium/) (Leaflet + OSM tiles) |

A single routing call (plus one geocode per endpoint) is made per request.

---

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python manage.py migrate          # create the SQLite DB
python manage.py import_stations  # load the 7,511 geocoded fuel stations
python manage.py runserver
```

Then open <http://127.0.0.1:8000/> for a small form, or call the API directly.

---

## API

### `GET /api/route/`

Plan a route and fuel strategy. Returns JSON.

Query parameters (also accepted as a JSON body on `POST`):

| Param | Required | Example |
|-------|----------|---------|
| `start` | yes | `New York, NY` or `40.7128,-74.0060` |
| `finish` (alias `end`) | yes | `Chicago, IL` |

```bash
curl "http://127.0.0.1:8000/api/route/?start=New%20York,%20NY&finish=Chicago,%20IL"
```

Response (abridged):

```jsonc
{
  "start":  { "query": "New York, NY", "label": "...", "lat": 40.71, "lon": -74.01 },
  "finish": { "query": "Chicago, IL",  "label": "...", "lat": 41.88, "lon": -87.62 },
  "route": {
    "total_distance_miles": 794.7,
    "estimated_drive_time_hours": 14.85,
    "geojson": { "type": "LineString", "coordinates": [[-74.0, 40.7], ...] }
  },
  "vehicle": { "max_range_miles": 500.0, "miles_per_gallon": 10.0 },
  "fuel_plan": {
    "feasible": true,
    "number_of_stops": 4,
    "total_gallons": 79.47,
    "total_fuel_cost_usd": 244.16,
    "stops": [
      {
        "name": "DELAWARE TRUCK STOP", "city": "Delaware", "state": "NJ",
        "price_per_gallon": 3.079,
        "distance_from_start_miles": 68.3,
        "detour_from_route_miles": 2.19,
        "gallons_purchased": 32.62,
        "cost_usd": 100.43
      }
      // ...
    ]
  },
  "map_url": "/api/route/map/?start=New York, NY&finish=Chicago, IL"
}
```

### `GET /api/route/map/`

Same parameters; returns a standalone **interactive HTML map** (folium/Leaflet)
showing the route, start/finish markers, and each fuel stop with its price and
gallons, plus a summary banner.

```
http://127.0.0.1:8000/api/route/map/?start=Los Angeles, CA&finish=New York, NY
```

---

## How it works

1. **Geocode** the start and finish (Nominatim, US-biased). `"lat,lon"` input
   skips the network call.
2. **Route** with OSRM — one request returns the full driving geometry and
   distance.
3. **Match stations to the route** ([`route_match.py`](routing/services/route_match.py)):
   a bounding-box DB prefilter, then each candidate station is projected onto a
   ~1-vertex-per-mile simplification of the route; stations within the
   `ROUTE_BUFFER_MILES` buffer (default 5 mi) are kept, deduped to the cheapest
   per mile.
4. **Optimize fuel stops** ([`optimizer.py`](routing/services/optimizer.py)) —
   see below.

### The optimization

This is the classic minimum-cost refuelling ("gas station") problem. The
optimizer walks the stations in order and, at each one, applies the optimal
greedy rule:

- If a **cheaper** station is reachable on the current tank, buy *just enough*
  here to coast to it.
- Otherwise this is the cheapest fuel within range, so **fill up** (capped at the
  trip's remaining need) and continue.

It enforces the 500-mile range as a hard constraint (no leg may exceed it) and
returns `feasible: false` with a reason when a gap can't be bridged. The
optimizer is verified against a brute-force reference in the test suite.

**Fuel-cost model.** Total gallons reported equals `distance / 10` — the whole
trip's fuel — so `total_fuel_cost_usd` is the complete cost of the journey. Fuel
burned before the first stop is billed at the first stop's price (we assume the
tank is filled at the first station, which must be within range of the origin).

---

## The fuel-price data & geocoding

The supplied `fuel-prices-for-be-assessment.csv` lists ~8k truck-stop prices but
**no coordinates**, which routing needs. Coordinates are attached **offline** at
build time using the free [GeoNames](https://www.geonames.org/) US gazetteer, by
[`scripts/build_geocoded_stations.py`](scripts/build_geocoded_stations.py),
producing the committed [`data/fuel_stations_geocoded.csv`](data/fuel_stations_geocoded.csv)
(7,511 US stations, 99.7% of the US rows matched; ~620 Canadian rows are out of
scope and dropped). This keeps the running app free of any bulk-geocoding calls.

To regenerate it:

```bash
curl -L https://download.geonames.org/export/dump/US.zip -o US.zip && unzip US.zip US.txt
python scripts/build_geocoded_stations.py --geonames US.txt
```

---

## Configuration

Overridable via environment variables (see [`fuelroute/settings.py`](fuelroute/settings.py)):
`VEHICLE_MAX_RANGE_MILES` (500), `VEHICLE_MILES_PER_GALLON` (10),
`ROUTE_BUFFER_MILES` (5), `OSRM_BASE_URL`, `NOMINATIM_BASE_URL`, `HTTP_USER_AGENT`.

## Tests

```bash
python manage.py test routing
```

Covers the optimizer (incl. an optimality check vs. brute force, range
feasibility, multi-stop long routes) and the route geometry — all offline.
```
