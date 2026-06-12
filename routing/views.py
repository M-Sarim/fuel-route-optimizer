from django.http import HttpResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from routing.services.mapview import render_map
from routing.services.planner import PlannerError, plan_route, result_to_dict


def _get_params(request):
    """Pull start/finish from query string or JSON/form body."""
    start = request.query_params.get("start") or request.data.get("start")
    finish = (request.query_params.get("finish")
              or request.query_params.get("end")
              or request.data.get("finish")
              or request.data.get("end"))
    return start, finish


class RoutePlanView(APIView):
    """Plan a fuel-optimal route between two US locations.

    Accepts ``start`` and ``finish`` (place names or ``"lat,lon"``) via query
    string (GET) or JSON body (POST).  Returns the route geometry, the optimal
    fuel stops, and the total fuel cost.
    """

    def get(self, request):
        return self._handle(request)

    def post(self, request):
        return self._handle(request)

    def _handle(self, request):
        start, finish = _get_params(request)
        try:
            result = plan_route(start, finish)
        except PlannerError as exc:
            return Response({"error": str(exc)},
                            status=status.HTTP_400_BAD_REQUEST)
        return Response(result_to_dict(result))


def route_map(request):
    """Return an interactive HTML map for a start/finish pair."""
    start = request.GET.get("start")
    finish = request.GET.get("finish") or request.GET.get("end")
    try:
        result = plan_route(start, finish)
    except PlannerError as exc:
        return HttpResponse(f"<h3>Error</h3><p>{exc}</p>", status=400)
    return HttpResponse(render_map(result))


def index(request):
    """Minimal landing page documenting the API."""
    html = """<!doctype html><html><head><meta charset="utf-8">
<title>Fuel-Optimal Route API</title>
<style>body{font-family:system-ui,sans-serif;max-width:760px;margin:40px auto;
padding:0 16px;line-height:1.5;color:#1f2937}code{background:#f3f4f6;padding:2px 6px;
border-radius:4px}a{color:#1d4ed8}h1{margin-bottom:.2em}form{margin:18px 0;
padding:16px;border:1px solid #e5e7eb;border-radius:10px}input{padding:8px;width:100%;
box-sizing:border-box;margin:4px 0 12px}button{padding:9px 18px;background:#1d4ed8;
color:#fff;border:0;border-radius:6px;cursor:pointer}</style></head><body>
<h1>&#9981; Fuel-Optimal Route API</h1>
<p>Plan a US road trip with cost-optimal fuel stops for a vehicle with a
500&nbsp;mile range at 10&nbsp;mpg, priced from real truck-stop fuel data.</p>
<form action="/api/route/map/" method="get" target="_blank">
  <label>Start</label>
  <input name="start" value="New York, NY" placeholder="City, ST or lat,lon">
  <label>Finish</label>
  <input name="finish" value="Chicago, IL" placeholder="City, ST or lat,lon">
  <button type="submit">Show route map</button>
</form>
<h3>Endpoints</h3>
<ul>
<li><code>GET /api/route/?start=New York, NY&finish=Chicago, IL</code> &mdash; JSON plan</li>
<li><code>GET /api/route/map/?start=...&finish=...</code> &mdash; interactive map</li>
</ul>
<p>Both accept place names or <code>"lat,lon"</code> pairs.</p>
</body></html>"""
    return HttpResponse(html)
