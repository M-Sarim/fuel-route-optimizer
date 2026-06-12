from django.db import models


class FuelStation(models.Model):
    """A truck-stop fuel station with a retail price and geocoded location.

    Coordinates are attached at build time (see
    ``scripts/build_geocoded_stations.py``) so that route matching can be done
    entirely against the local database without any per-request geocoding.
    """

    opis_id = models.CharField(max_length=32, db_index=True)
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=128)
    state = models.CharField(max_length=2, db_index=True)
    retail_price = models.FloatField(help_text="Retail diesel price, USD per gallon")
    lat = models.FloatField()
    lon = models.FloatField()

    class Meta:
        indexes = [
            # Bounding-box prefilter on a route's lat/lon window.
            models.Index(fields=["lat", "lon"]),
        ]

    def __str__(self):
        return f"{self.name} ({self.city}, {self.state}) ${self.retail_price:.3f}"
