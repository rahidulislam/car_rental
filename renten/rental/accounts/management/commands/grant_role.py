from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from renten.rental.accounts.domain import Role
from renten.rental.accounts.services import StaffService
from renten.shared.clock import SystemClock
from renten.shared.errors import DomainError


class Command(BaseCommand):
    help = (
        "Give an existing user account a staff role, e.g. the company's first "
        "owner: manage.py grant_role owner@example.com owner (email or phone)"
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("login", help="email or phone number")
        parser.add_argument("role", choices=[r.value for r in Role])

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            member = StaffService(SystemClock()).grant_from_console(
                login=options["login"], role=Role(options["role"])
            )
        except DomainError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(f"{options['login']} is now {member.role}")
