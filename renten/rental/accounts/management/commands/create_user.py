import getpass
from typing import Any

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import IntegrityError

from renten.rental.accounts.models import User
from renten.shared.phones import InvalidPhone


class Command(BaseCommand):
    help = (
        "Create a sign-in account, e.g. for the company's first owner, then "
        "give it a role with grant_role: manage.py create_user 01711223344 "
        '--email owner@example.com --name "Owner Name"'
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("phone")
        parser.add_argument("--email", default="")
        parser.add_argument("--name", default="")

    def handle(self, *args: Any, **options: Any) -> None:
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Password (again): "):
            raise CommandError("the passwords do not match")
        try:
            validate_password(password)
            user = User.objects.create_user(
                options["phone"],
                password,
                email=options["email"],
                name=options["name"],
            )
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from error
        except InvalidPhone as error:
            raise CommandError(str(error)) from error
        except IntegrityError:
            raise CommandError("an account with this phone or email exists") from None
        self.stdout.write(f"Created account {user.phone}")
