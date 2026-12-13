from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from renten.rental.demo.services import load_demo
from renten.shared.clock import SystemClock


class Command(BaseCommand):
    help = (
        "Fill the site with sample pickup points, cars and prices (made-up "
        "numbers) and the starting home page. For development and demos."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--refresh-home",
            action="store_true",
            help="Also put the starting home page sections back.",
        )
        parser.add_argument(
            "--allow-production",
            action="store_true",
            help="Run even with DEBUG off (a staging or demo server).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG and not options["allow_production"]:
            raise CommandError(
                "DEBUG is off. Demo prices are made up; pass --allow-production "
                "only on a staging or demo server."
            )
        result = load_demo(SystemClock(), refresh_home=options["refresh_home"])
        self.stdout.write(
            self.style.SUCCESS(
                f"Demo data added: {result.locations} pickup points, "
                f"{result.categories} car types, {result.vehicles} cars. "
                "Prices are samples: change them in /manage/."
            )
        )
