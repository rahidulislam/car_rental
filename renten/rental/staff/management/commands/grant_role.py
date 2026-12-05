from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from renten.rental.staff.domain import Role
from renten.rental.staff.services import StaffService
from renten.shared.clock import SystemClock
from renten.shared.errors import DomainError


class Command(BaseCommand):
    help = (
        "Give an existing user account a staff role, e.g. the company's first "
        "owner: manage.py grant_role owner@example.com owner"
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("email")
        parser.add_argument("role", choices=[r.value for r in Role])

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            member = StaffService(SystemClock()).grant_from_console(
                email=options["email"], role=Role(options["role"])
            )
        except DomainError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(f"{options['email']} is now {member.role}")
