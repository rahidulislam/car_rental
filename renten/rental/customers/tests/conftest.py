from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from renten.rental.customers.models import Customer
from renten.rental.customers.services import CustomerService
from renten.shared.clock import FixedClock
from renten.shared.permissions import DEFAULT_ROLE_PERMISSIONS
from renten.shared.storage import PrivateFileSystemStorage
from renten.shared.testing import StaticActor

NOW = datetime(2026, 12, 1, 6, 0, tzinfo=UTC)  # 12:00 in Dhaka
NAME, PHONE = "Rahima Khatun", "01711-223344"


def photo_with_gps() -> BytesIO:
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: (23.0, 48.0, 0.0)}
    out = BytesIO()
    Image.new("RGB", (30, 20), "blue").save(out, "JPEG", exif=exif)
    out.seek(0)
    return out


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def storage(tmp_path: Path) -> PrivateFileSystemStorage:
    return PrivateFileSystemStorage(location=tmp_path / "kyc")


@pytest.fixture
def customers(clock: FixedClock, storage: PrivateFileSystemStorage) -> CustomerService:
    return CustomerService(clock, storage)


@pytest.fixture
def staff() -> StaticActor:
    return StaticActor(DEFAULT_ROLE_PERMISSIONS["staff"])


@pytest.fixture
def customer(customers: CustomerService, staff: StaticActor) -> Customer:
    return customers.register_customer(staff, name=NAME, phone=PHONE)
