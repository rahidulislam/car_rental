import pytest
from django.core.management import CommandError, call_command

from accounts.models import User
from renten.rental.staff.models import Membership

pytestmark = pytest.mark.django_db


def test_grant_role_makes_the_first_owner() -> None:
    User(email="boss@example.com", username="boss", phone="0").save()
    call_command("grant_role", "boss@example.com", "owner")
    assert Membership.objects.get().role == "owner"


def test_grant_role_reports_an_unknown_email() -> None:
    with pytest.raises(CommandError, match="no user account"):
        call_command("grant_role", "nobody@example.com", "owner")
