"""``/manage/`` access and the dashboard page."""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse

from renten.rental.bookings.tests.conftest import World, at
from renten.rental.manage import views
from renten.rental.manage.tests.conftest import PASSWORD, make_user

DASHBOARD = reverse("manage:dashboard")


@pytest.fixture
def frozen(world: World, monkeypatch: pytest.MonkeyPatch) -> World:
    monkeypatch.setattr(views, "clock", lambda: world.clock)
    return world


def signed_in(email: str, *roles: str, **kwargs: bool) -> Client:
    client = Client()
    client.force_login(make_user(email, *roles, **kwargs))
    return client


def test_visitors_are_sent_to_the_staff_sign_in(db: None) -> None:
    response = Client().get(DASHBOARD)
    assert response.status_code == 302
    assert response["Location"] == f"{reverse('manage:login')}?next={DASHBOARD}"


@pytest.mark.parametrize(
    ("roles", "kwargs"),
    [(("staff",), {"staff": False}), ((), {}), (("editor",), {})],
    ids=["customer", "staff flag without role", "editor"],
)
def test_users_without_a_dashboard_role_get_403(
    db: None, roles: tuple[str, ...], kwargs: dict[str, bool]
) -> None:
    client = signed_in("u@example.com", *roles, **kwargs)
    assert client.get(DASHBOARD).status_code == 403


def test_staff_see_todays_work_but_not_revenue(frozen: World) -> None:
    start = at(1, 15)
    booking = frozen.bookings.book_at_counter(
        frozen.owner, frozen.request(start, start + timedelta(days=1))
    )

    response = signed_in("s@example.com", "staff").get(DASHBOARD)

    assert response.status_code == 200
    page = response.content.decode()
    assert booking.ref in page
    assert "15:00" in page  # shown in Dhaka time
    assert "Booked this month" not in page
    assert "Pricing" not in page  # manager+ section hidden from staff
    assert 'aria-current="page"' in page


def test_managers_see_booked_value_in_taka(frozen: World) -> None:
    start = at(2, 10)
    frozen.bookings.book_at_counter(
        frozen.owner, frozen.request(start, start + timedelta(days=30))
    )
    page = signed_in("m@example.com", "manager").get(DASHBOARD).content.decode()
    assert "Booked this month" in page
    assert "৳1,50,000" in page


def test_an_empty_day_says_so(frozen: World) -> None:
    page = signed_in("o@example.com", superuser=True).get(DASHBOARD).content.decode()
    assert "No pickups today." in page
    assert "No returns due today." in page
    assert "Nothing needs attention right now." in page


def test_dashboard_refuses_post(frozen: World) -> None:
    client = signed_in("s@example.com", "staff")
    assert client.post(DASHBOARD).status_code == 405


def test_staff_can_sign_in_and_out(db: None) -> None:
    make_user("s@example.com", "staff")
    client = Client()
    assert client.get(reverse("manage:login")).status_code == 200

    response = client.post(
        reverse("manage:login"), {"username": "s@example.com", "password": PASSWORD}
    )
    assert response.status_code == 302
    assert response["Location"] == DASHBOARD

    response = client.post(reverse("manage:logout"))
    assert response["Location"] == reverse("manage:login")
    assert client.get(DASHBOARD).status_code == 302


def test_a_wrong_password_shows_an_error(db: None) -> None:
    make_user("s@example.com", "staff")
    response = Client().post(
        reverse("manage:login"), {"username": "s@example.com", "password": "nope"}
    )
    assert response.status_code == 200
    assert "do not match a staff account" in response.content.decode()
