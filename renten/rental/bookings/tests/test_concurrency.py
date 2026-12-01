"""FR-05 acceptance: two simultaneous holds on the last free vehicle give
exactly one HELD; the other gets NoVehicleAvailable. Real connections."""

import threading

import pytest
from django.db import connection

from renten.rental.bookings.models import Booking
from renten.rental.bookings.services import NoVehicleAvailable
from renten.rental.bookings.tests.conftest import at, build_world


@pytest.mark.django_db(transaction=True)
def test_two_simultaneous_holds_on_the_last_vehicle() -> None:
    world = build_world(vehicle_count=1)
    second = world.add_customer("01711000002")
    requests = [world.request(at(3), at(5)), world.request(at(4), at(6), second)]
    barrier = threading.Barrier(2)
    outcomes: list[str] = []

    def hold(index: int) -> None:
        try:
            barrier.wait()
            world.bookings.hold(world.owner, requests[index])
            outcomes.append("held")
        except NoVehicleAvailable:
            outcomes.append("refused")
        finally:
            connection.close()

    threads = [threading.Thread(target=hold, args=(i,)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert sorted(outcomes) == ["held", "refused"]
    assert Booking.objects.filter(status="HELD").count() == 1
