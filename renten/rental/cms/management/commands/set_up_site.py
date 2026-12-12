from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from renten.rental.cms.setup import set_up_site


class Command(BaseCommand):
    help = "Create the customer site's home page in each language (safe to rerun)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--refresh",
            action="store_true",
            help="Put the starting home page sections back (loses editors' changes).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        home = set_up_site(refresh=options["refresh"])
        self.stdout.write(self.style.SUCCESS(f"Home page ready: {home.title}"))
