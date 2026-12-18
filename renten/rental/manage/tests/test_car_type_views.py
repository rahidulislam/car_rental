"""The car type pages (FR-01): list, add, edit and photo upload."""

from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse
from PIL import Image

from renten.rental.bookings.tests.conftest import World
from renten.rental.fleet.models import VehicleCategory
from renten.rental.manage import views
from renten.rental.manage.tests.conftest import make_user

LIST = reverse("manage:car_types")
NEW = reverse("manage:new_car_type")


@pytest.fixture
def frozen(world: World, monkeypatch: pytest.MonkeyPatch) -> World:
    monkeypatch.setattr(views, "clock", lambda: world.clock)
    return world


def signed_in(role: str) -> Client:
    client = Client()
    client.force_login(make_user(f"{role}@example.com", role))
    return client


def url(category: VehicleCategory, name: str = "car_type") -> str:
    return reverse(f"manage:{name}", args=[category.public_id])


def jpeg(name: str = "noah.jpg") -> SimpleUploadedFile:
    out = BytesIO()
    Image.new("RGB", (1200, 900), "white").save(out, "JPEG")
    return SimpleUploadedFile(name, out.getvalue(), content_type="image/jpeg")


DETAILS = {
    "name": "Toyota Axio",
    "kind": "SEDAN",
    "seats": "4",
    "bags": "2",
    "transmission": "AUTOMATIC",
    "fuel": "OCTANE",
    "description": "",
}


def test_managers_see_each_car_type_with_its_cars(frozen: World) -> None:
    page = signed_in("manager").get(LIST).content.decode()

    assert "Car types" in page
    assert url(frozen.category) in page
    assert "4 cars in fleet" in page
    assert "/static/img/cars/noah.webp" in page  # what customers see now
    assert "Sample photo" in page
    assert "Needs its own photo" in page
    assert "1 car type has no photo of its own" in page
    assert 'aria-current="page">Car types' in page  # the tab


def test_the_car_list_links_to_car_types(frozen: World) -> None:
    page = signed_in("manager").get(reverse("manage:cars")).content.decode()
    assert f'href="{LIST}"' in page


def test_adding_a_car_type_opens_it_for_its_photo(frozen: World) -> None:
    response = signed_in("manager").post(NEW, DETAILS)

    axio = VehicleCategory.objects.get(name="Toyota Axio")
    assert axio.slug == "toyota-axio"
    assert response.status_code == 302
    assert response["Location"] == url(axio)


def test_bad_details_show_errors_and_save_nothing(frozen: World) -> None:
    page = signed_in("manager").post(NEW, DETAILS | {"seats": "0", "name": ""})
    html = page.content.decode()

    assert page.status_code == 200
    assert "This field is required." in html
    assert "Ensure this value is greater than or equal to 1." in html
    assert not VehicleCategory.objects.filter(seats=0).exists()


def test_editing_saves_details_but_not_the_slug(frozen: World) -> None:
    client = signed_in("manager")
    page = client.get(url(frozen.category)).content.decode()
    assert "/cars/noah/" in page  # the web address, shown read-only

    response = client.post(url(frozen.category), DETAILS | {"name": "Toyota Noah"})

    assert response.status_code == 302
    frozen.category.refresh_from_db()
    assert (frozen.category.name, frozen.category.slug) == ("Toyota Noah", "noah")


def test_uploading_a_photo_shows_it_here_and_on_the_customer_site(
    frozen: World,
) -> None:
    client = signed_in("manager")

    response = client.post(url(frozen.category, "car_type_photo"), {"photo": jpeg()})

    assert response.status_code == 302
    frozen.category.refresh_from_db()
    photo_url = frozen.category.photo.url
    assert photo_url.endswith(".webp")
    assert photo_url in client.get(url(frozen.category)).content.decode()
    edit_page = client.get(url(frozen.category)).content.decode()
    assert "Replace photo" in edit_page
    assert "Sample photo" not in edit_page
    customer_page = Client().get("/en/cars/noah/").content.decode()
    assert f'src="{photo_url}"' in customer_page
    assert "/static/img/cars/noah.webp" not in customer_page


def test_a_file_that_is_not_a_photo_gets_a_clear_error(frozen: World) -> None:
    fake = SimpleUploadedFile("car.jpg", b"not really", content_type="image/jpeg")

    page = signed_in("manager").post(
        url(frozen.category, "car_type_photo"), {"photo": fake}
    )

    assert page.status_code == 200
    assert "This file could not be used." in page.content.decode()
    frozen.category.refresh_from_db()
    assert not frozen.category.photo


def test_removing_the_photo_brings_back_the_sample(frozen: World) -> None:
    client = signed_in("manager")
    client.post(url(frozen.category, "car_type_photo"), {"photo": jpeg()})

    response = client.post(url(frozen.category, "remove_car_type_photo"))

    assert response.status_code == 302
    frozen.category.refresh_from_db()
    assert not frozen.category.photo
    assert (
        "/static/img/cars/noah.webp" in Client().get("/en/cars/noah/").content.decode()
    )


def test_counter_staff_cannot_open_or_change_car_types(frozen: World) -> None:
    client = signed_in("staff")

    assert client.get(LIST).status_code == 403
    assert client.get(NEW).status_code == 403
    assert client.get(url(frozen.category)).status_code == 403
    assert (
        client.post(url(frozen.category, "car_type_photo"), {"photo": jpeg()})
    ).status_code == 403
    frozen.category.refresh_from_db()
    assert not frozen.category.photo


def test_unknown_car_type_is_404(frozen: World) -> None:
    missing = VehicleCategory()  # unsaved: a fresh public id
    client = signed_in("manager")
    assert client.get(url(missing)).status_code == 404
    assert client.post(url(missing, "remove_car_type_photo")).status_code == 404
