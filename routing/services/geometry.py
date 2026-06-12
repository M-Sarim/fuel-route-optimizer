import math

EARTH_RADIUS_MILES = 3958.7613
MILES_PER_DEGREE_LAT = 69.0


def haversine_miles(lat1, lon1, lat2, lon2):
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (math.sin(dphi / 2) ** 2
         + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2)
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


def _to_xy(lat, lon, ref_lat):
    miles_per_deg_lon = MILES_PER_DEGREE_LAT * math.cos(math.radians(ref_lat))
    return lon * miles_per_deg_lon, lat * MILES_PER_DEGREE_LAT


def cumulative_miles(points):
    cum = [0.0]
    for (lat1, lon1), (lat2, lon2) in zip(points, points[1:]):
        cum.append(cum[-1] + haversine_miles(lat1, lon1, lat2, lon2))
    return cum


def project_point_to_polyline(lat, lon, points, cum):
    px, py = _to_xy(lat, lon, lat)
    best_perp = float("inf")
    best_along = 0.0
    for i in range(len(points) - 1):
        ax, ay = _to_xy(points[i][0], points[i][1], lat)
        bx, by = _to_xy(points[i + 1][0], points[i + 1][1], lat)
        dx, dy = bx - ax, by - ay
        seg_len2 = dx * dx + dy * dy
        if seg_len2 == 0.0:
            t = 0.0
        else:
            t = ((px - ax) * dx + (py - ay) * dy) / seg_len2
            t = max(0.0, min(1.0, t))
        cx, cy = ax + t * dx, ay + t * dy
        perp = math.hypot(px - cx, py - cy)
        if perp < best_perp:
            best_perp = perp
            best_along = cum[i] + t * math.sqrt(seg_len2)
    return best_perp, best_along


def bounding_box(points, pad_miles):
    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    min_lat, max_lat = min(lats), max(lats)
    min_lon, max_lon = min(lons), max(lons)
    mid_lat = (min_lat + max_lat) / 2
    pad_lat = pad_miles / MILES_PER_DEGREE_LAT
    pad_lon = pad_miles / (MILES_PER_DEGREE_LAT * max(math.cos(math.radians(mid_lat)), 0.01))
    return (min_lat - pad_lat, max_lat + pad_lat,
            min_lon - pad_lon, max_lon + pad_lon)


def simplify_by_spacing(points, cum, spacing_miles):
    if not points:
        return points, cum
    kept_points = [points[0]]
    kept_cum = [cum[0]]
    last = cum[0]
    for point, distance in zip(points[1:-1], cum[1:-1]):
        if distance - last >= spacing_miles:
            kept_points.append(point)
            kept_cum.append(distance)
            last = distance
    kept_points.append(points[-1])
    kept_cum.append(cum[-1])
    return kept_points, kept_cum
