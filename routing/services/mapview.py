import folium


def render_map(result):
    points = result.points
    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    center = [(min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2]

    fmap = folium.Map(location=center, zoom_start=5, tiles="OpenStreetMap")

    folium.PolyLine(points, color="#1d4ed8", weight=5, opacity=0.8,
                    tooltip="Driving route").add_to(fmap)

    folium.Marker(
        [result.start["lat"], result.start["lon"]],
        tooltip=f"Start: {result.start['query']}",
        icon=folium.Icon(color="green", icon="play", prefix="fa"),
    ).add_to(fmap)
    folium.Marker(
        [result.finish["lat"], result.finish["lon"]],
        tooltip=f"Finish: {result.finish['query']}",
        icon=folium.Icon(color="red", icon="flag-checkered", prefix="fa"),
    ).add_to(fmap)

    for number, stop in enumerate(result.plan.stops, start=1):
        station = stop.candidate.station
        if station is None:
            continue
        popup = folium.Popup(
            f"<b>Stop {number}: {station.name}</b><br>"
            f"{station.address}<br>{station.city}, {station.state}<br>"
            f"Price: ${stop.candidate.price:.3f}/gal<br>"
            f"Mile {stop.candidate.along_miles:.0f} of route<br>"
            f"Buy {stop.gallons:.1f} gal → ${stop.cost:.2f}",
            max_width=280,
        )
        folium.Marker(
            [station.lat, station.lon], popup=popup,
            tooltip=f"Fuel stop {number}: ${stop.candidate.price:.3f}/gal",
            icon=folium.Icon(color="orange", icon="gas-pump", prefix="fa"),
        ).add_to(fmap)

    plan = result.plan
    banner = (
        f'<div style="position:fixed;top:10px;left:50px;z-index:9999;'
        f'background:white;padding:10px 14px;border:1px solid #ccc;'
        f'border-radius:8px;font-family:sans-serif;font-size:13px;'
        f'box-shadow:0 1px 4px rgba(0,0,0,.2)">'
        f'<b>{result.start["query"]} → {result.finish["query"]}</b><br>'
        f'Distance: {result.distance_miles:.0f} mi &nbsp;|&nbsp; '
        f'Stops: {len(plan.stops)} &nbsp;|&nbsp; '
        f'Fuel: {plan.total_gallons:.0f} gal &nbsp;|&nbsp; '
        f'<b>Total: ${plan.total_cost:.2f}</b></div>'
    )
    fmap.get_root().html.add_child(folium.Element(banner))

    return fmap.get_root().render()
