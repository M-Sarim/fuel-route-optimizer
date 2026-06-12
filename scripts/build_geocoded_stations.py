"""Build a geocoded fuel-station dataset from the raw assessment CSV.

The raw file ``fuel-prices-for-be-assessment.csv`` lists ~8k truck-stop fuel
prices but contains **no coordinates**. Routing needs lat/lon, so this script
attaches them *offline* using the free GeoNames US gazetteer (``US.txt``), which
contains every populated place in the United States.

It is a *build-time* tool. Run it once to produce
``data/fuel_stations_geocoded.csv`` (committed to the repo) so that the Django
app never needs the 70 MB GeoNames download or any network calls at import time.

Usage
-----
    # 1. download the free GeoNames US dump (once):
    #    curl -L https://download.geonames.org/export/dump/US.zip -o US.zip
    #    unzip US.zip US.txt
    python scripts/build_geocoded_stations.py \
        --raw fuel-prices-for-be-assessment.csv \
        --geonames US.txt \
        --out data/fuel_stations_geocoded.csv

Matching strategy (best-effort, offline):
  * Build an index of GeoNames populated places keyed by (NAME, STATE),
    keeping the highest-population entry for ambiguous names.
  * Normalise both sides ("ST"/"SAINT", "MC DERMITT"->"MCDERMITT", drop
    punctuation) to maximise hits on truck-stop town spellings.
  * Stations in Canadian provinces (AB, BC, MB, ... ) are dropped: the
    assignment is USA-only and they would never sit near a US route.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys

# Canadian provinces / territories that appear in the raw file but are out of scope.
NON_US_STATES = {
    "AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT",
}


def normalise(name: str) -> str:
    """Aggressively normalise a place name for fuzzy matching."""
    n = name.upper().strip()
    n = n.replace("SAINTE ", "STE ").replace("SAINT ", "ST ")
    n = re.sub(r"[^A-Z0-9 ]", " ", n)        # drop punctuation
    n = re.sub(r"\s+", " ", n).strip()
    return n


def variants(name: str):
    """Yield candidate keys for a place name to widen matching."""
    base = normalise(name)
    seen = set()
    for v in (base,
              base.replace("ST ", "SAINT "),
              base.replace("STE ", "SAINTE "),
              base.replace(" ", "")):          # "MC DERMITT" -> "MCDERMITT"
        if v and v not in seen:
            seen.add(v)
            yield v


def build_geonames_index(path: str) -> dict:
    """Index GeoNames populated places (feature class 'P') by (name, state).

    GeoNames ``US.txt`` columns (tab separated): geonameid, name, asciiname,
    alternatenames, latitude, longitude, feature_class, feature_code, country,
    cc2, admin1(state), admin2, admin3, admin4, population, ...
    """
    index: dict = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            parts = line.split("\t")
            if len(parts) < 15 or parts[6] != "P":
                continue
            state = parts[10]
            try:
                lat, lon = float(parts[4]), float(parts[5])
            except ValueError:
                continue
            population = int(parts[14]) if parts[14].strip() else 0
            for key_name in variants(parts[2]):       # asciiname
                key = (key_name, state)
                prev = index.get(key)
                if prev is None or population > prev[2]:
                    index[key] = (lat, lon, population)
    return index


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", default="fuel-prices-for-be-assessment.csv")
    ap.add_argument("--geonames", default="US.txt")
    ap.add_argument("--out", default="data/fuel_stations_geocoded.csv")
    args = ap.parse_args()

    print(f"Indexing GeoNames places from {args.geonames} ...", file=sys.stderr)
    index = build_geonames_index(args.geonames)
    print(f"  {len(index):,} place keys indexed", file=sys.stderr)

    def lookup(city: str, state: str):
        for key_name in variants(city):
            hit = index.get((key_name, state))
            if hit:
                return hit[0], hit[1]
        return None

    rows_out = []
    matched = dropped_non_us = unmatched = 0
    with open(args.raw, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            state = r["State"].strip().upper()
            if state in NON_US_STATES:
                dropped_non_us += 1
                continue
            coords = lookup(r["City"].strip(), state)
            if coords is None:
                unmatched += 1
                continue
            try:
                price = float(r["Retail Price"])
            except (ValueError, KeyError):
                continue
            matched += 1
            rows_out.append({
                "opis_id": r["OPIS Truckstop ID"].strip(),
                "name": r["Truckstop Name"].strip(),
                "address": r["Address"].strip(),
                "city": r["City"].strip(),
                "state": state,
                "retail_price": f"{price:.4f}",
                "lat": f"{coords[0]:.6f}",
                "lon": f"{coords[1]:.6f}",
            })

    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=[
            "opis_id", "name", "address", "city", "state",
            "retail_price", "lat", "lon",
        ])
        writer.writeheader()
        writer.writerows(rows_out)

    print(f"geocoded={matched:,}  non_us_dropped={dropped_non_us:,}  "
          f"unmatched={unmatched:,}  ->  {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
