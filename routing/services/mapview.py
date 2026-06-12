"""Render a RouteResult as an interactive Leaflet map (via folium)."""
from __future__ import annotations

import folium

from routing.services.planner import RouteResult


def render_map(res: RouteResult) -> str:
    """Return standalone HTML for an interactive map of the route + fuel stops."""
    pts = res.points
    lats = [p[0] for p in pts]
    lons = [p[1] for p in pts]
    center = [(min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2]

    fmap = folium.Map(location=center, zoom_start=5, tiles="OpenStreetMap")

    # The driving route.
    folium.PolyLine(pts, color="#1d4ed8", weight=5, opacity=0.8,
                    tooltip="Driving route").add_to(fmap)

    # Start / finish markers.
    folium.Marker(
        [res.start["lat"], res.start["lon"]],
        tooltip=f"Start: {res.start['query']}",
        icon=folium.Icon(color="green", icon="play", prefix="fa"),
    ).add_to(fmap)
    folium.Marker(
        [res.finish["lat"], res.finish["lon"]],
        tooltip=f"Finish: {res.finish['query']}",
        icon=folium.Icon(color="red", icon="flag-checkered", prefix="fa"),
    ).add_to(fmap)

    # Fuel-stop markers.
    for i, stop in enumerate(res.plan.stops, start=1):
        st = stop.candidate.station
        if st is None:
            continue
        popup = folium.Popup(
            f"<b>Stop {i}: {st.name}</b><br>"
            f"{st.address}<br>{st.city}, {st.state}<br>"
            f"Price: ${stop.candidate.price:.3f}/gal<br>"
            f"Mile {stop.candidate.along_miles:.0f} of route<br>"
            f"Buy {stop.gallons:.1f} gal → ${stop.cost:.2f}",
            max_width=280,
        )
        folium.Marker(
            [st.lat, st.lon], popup=popup,
            tooltip=f"Fuel stop {i}: ${stop.candidate.price:.3f}/gal",
            icon=folium.Icon(color="orange", icon="gas-pump", prefix="fa"),
        ).add_to(fmap)

    # Summary banner.
    plan = res.plan
    banner = (
        f'<div style="position:fixed;top:10px;left:50px;z-index:9999;'
        f'background:white;padding:10px 14px;border:1px solid #ccc;'
        f'border-radius:8px;font-family:sans-serif;font-size:13px;'
        f'box-shadow:0 1px 4px rgba(0,0,0,.2)">'
        f'<b>{res.start["query"]} → {res.finish["query"]}</b><br>'
        f'Distance: {res.distance_miles:.0f} mi &nbsp;|&nbsp; '
        f'Stops: {len(plan.stops)} &nbsp;|&nbsp; '
        f'Fuel: {plan.total_gallons:.0f} gal &nbsp;|&nbsp; '
        f'<b>Total: ${plan.total_cost:.2f}</b></div>'
    )
    fmap.get_root().html.add_child(folium.Element(banner))

    return fmap.get_root().render()
