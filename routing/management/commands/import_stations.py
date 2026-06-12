"""Load the bundled, pre-geocoded fuel-station CSV into the database."""
import csv

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from routing.models import FuelStation


class Command(BaseCommand):
    help = "Import geocoded fuel stations from the bundled CSV into the database."

    def add_arguments(self, parser):
        parser.add_argument(
            "--path",
            default=settings.GEOCODED_STATIONS_CSV,
            help="Path to the geocoded stations CSV.",
        )

    def handle(self, *args, **options):
        path = options["path"]
        try:
            fh = open(path, newline="", encoding="utf-8")
        except OSError as exc:
            raise CommandError(f"Cannot open {path}: {exc}")

        with fh:
            reader = csv.DictReader(fh)
            stations = []
            for row in reader:
                try:
                    stations.append(FuelStation(
                        opis_id=row["opis_id"],
                        name=row["name"],
                        address=row["address"],
                        city=row["city"],
                        state=row["state"],
                        retail_price=float(row["retail_price"]),
                        lat=float(row["lat"]),
                        lon=float(row["lon"]),
                    ))
                except (KeyError, ValueError) as exc:
                    self.stderr.write(f"skipping malformed row: {exc}")

        FuelStation.objects.all().delete()
        FuelStation.objects.bulk_create(stations, batch_size=1000)
        self.stdout.write(self.style.SUCCESS(
            f"Imported {len(stations):,} fuel stations from {path}"
        ))
