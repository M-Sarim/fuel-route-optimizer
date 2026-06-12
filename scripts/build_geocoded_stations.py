import argparse
import csv
import re
import sys

NON_US_STATES = {
    "AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT",
}


def normalise(name):
    n = name.upper().strip()
    n = n.replace("SAINTE ", "STE ").replace("SAINT ", "ST ")
    n = re.sub(r"[^A-Z0-9 ]", " ", n)
    n = re.sub(r"\s+", " ", n).strip()
    return n


def variants(name):
    base = normalise(name)
    seen = set()
    for candidate in (base,
                      base.replace("ST ", "SAINT "),
                      base.replace("STE ", "SAINTE "),
                      base.replace(" ", "")):
        if candidate and candidate not in seen:
            seen.add(candidate)
            yield candidate


def build_geonames_index(path):
    index = {}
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
            for key_name in variants(parts[2]):
                key = (key_name, state)
                existing = index.get(key)
                if existing is None or population > existing[2]:
                    index[key] = (lat, lon, population)
    return index


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", default="fuel-prices-for-be-assessment.csv")
    parser.add_argument("--geonames", default="US.txt")
    parser.add_argument("--out", default="data/fuel_stations_geocoded.csv")
    args = parser.parse_args()

    print(f"Indexing GeoNames places from {args.geonames} ...", file=sys.stderr)
    index = build_geonames_index(args.geonames)
    print(f"  {len(index):,} place keys indexed", file=sys.stderr)

    def lookup(city, state):
        for key_name in variants(city):
            hit = index.get((key_name, state))
            if hit:
                return hit[0], hit[1]
        return None

    rows_out = []
    matched = dropped_non_us = unmatched = 0
    with open(args.raw, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            state = row["State"].strip().upper()
            if state in NON_US_STATES:
                dropped_non_us += 1
                continue
            coords = lookup(row["City"].strip(), state)
            if coords is None:
                unmatched += 1
                continue
            try:
                price = float(row["Retail Price"])
            except (ValueError, KeyError):
                continue
            matched += 1
            rows_out.append({
                "opis_id": row["OPIS Truckstop ID"].strip(),
                "name": row["Truckstop Name"].strip(),
                "address": row["Address"].strip(),
                "city": row["City"].strip(),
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
