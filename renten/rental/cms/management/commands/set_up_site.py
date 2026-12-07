from typing import Any

from django.core.management.base import BaseCommand

from renten.rental.cms.setup import set_up_site


class Command(BaseCommand):
    help = "Create the customer site's home page in each language (safe to rerun)."

    def handle(self, *args: Any, **options: Any) -> None:
        home = set_up_site()
        self.stdout.write(self.style.SUCCESS(f"Home page ready: {home.title}"))
