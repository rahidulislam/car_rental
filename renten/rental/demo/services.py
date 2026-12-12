"""Sample fleet and prices so a new or development site is never empty.

Only for development, staging and sales demos: names are real car models,
but every price, deposit and registration number here is made up, and the
pickup points carry [PLACEHOLDER] addresses. Replace them in /manage/ before
real customers book. Loading twice adds nothing new.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from renten.rental.cms.setup import set_up_site
from renten.rental.fleet.domain import Fuel, Transmission, VehicleKind
from renten.rental.fleet.services import FleetService
from renten.rental.pricing.services import PricingService
from renten.shared.actors import ActorRef
from renten.shared.clock import Clock
from renten.shared.money import Money
from renten.shared.permissions import FLEET_MANAGE, PRICING_MANAGE


@dataclass(frozen=True, slots=True)
class DemoActor:
    permissions: frozenset[str] = frozenset({FLEET_MANAGE, PRICING_MANAGE})
    ref: ActorRef = field(default_factory=lambda: ActorRef.system("load_demo"))


LOCATIONS = [
    ("গুলশান", "gulshan"),
    ("ধানমন্ডি", "dhanmondi"),
    ("উত্তরা", "uttara"),
    ("শাহজালাল বিমানবন্দর", "airport"),
]

# name, slug, kind, seats, bags, transmission, fuel, daily, chauffeur, cars, text
CARS = [
    (
        "Toyota Axio",
        "axio",
        VehicleKind.SEDAN,
        4,
        2,
        Transmission.AUTOMATIC,
        Fuel.OCTANE,
        4_000,
        1_000,
        3,
        "শহরের ভেতরে চলাফেরা আর ছোট পরিবারের জন্য আরামদায়ক সেডান। এসি, সাশ্রয়ী জ্বালানি।",
    ),
    (
        "Toyota Premio",
        "premio",
        VehicleKind.SEDAN,
        4,
        3,
        Transmission.AUTOMATIC,
        Fuel.OCTANE,
        5_000,
        1_000,
        2,
        "অফিস মিটিং বা এয়ারপোর্টে যাওয়ার জন্য বড় আর শান্ত সেডান।",
    ),
    (
        "Toyota Noah",
        "noah",
        VehicleKind.MICROBUS,
        7,
        4,
        Transmission.AUTOMATIC,
        Fuel.OCTANE,
        6_500,
        1_200,
        3,
        "পরিবার বা ছোট দল নিয়ে ঢাকার বাইরে যাওয়ার জন্য ৭ আসনের মাইক্রোবাস।",
    ),
    (
        "Toyota Hiace",
        "hiace",
        VehicleKind.MICROBUS,
        11,
        6,
        Transmission.MANUAL,
        Fuel.DIESEL,
        8_500,
        1_500,
        2,
        "বড় দল, বিয়ে বা অফিসের ট্রিপের জন্য ১১ আসনের মাইক্রোবাস।",
    ),
    (
        "Mitsubishi Pajero Sport",
        "pajero-sport",
        VehicleKind.SUV,
        7,
        4,
        Transmission.AUTOMATIC,
        Fuel.DIESEL,
        10_000,
        1_500,
        2,
        "পাহাড় বা খারাপ রাস্তায় নিশ্চিন্ত যাত্রার জন্য শক্তিশালী SUV।",
    ),
    (
        "Toyota Land Cruiser Prado",
        "prado",
        VehicleKind.PREMIUM,
        7,
        4,
        Transmission.AUTOMATIC,
        Fuel.DIESEL,
        15_000,
        2_000,
        1,
        "বিশেষ অনুষ্ঠান আর ভিআইপি অতিথিদের জন্য প্রিমিয়াম SUV।",
    ),
]


@dataclass(frozen=True, slots=True)
class DemoResult:
    locations: int
    categories: int
    vehicles: int


def load_demo(clock: Clock, *, refresh_home: bool = False) -> DemoResult:
    """Add the sample pickup points, cars and prices that are missing, and
    make sure the home page exists in every language."""
    actor = DemoActor()
    fleet = FleetService(clock)
    pricing = PricingService(clock)
    have_locations = {row.name for row in fleet.locations()}
    added_locations = 0
    first_location = None
    for name, slug in LOCATIONS:
        if name in have_locations:
            continue
        location = fleet.create_location(
            actor, name=name, slug=f"demo-{slug}", address="[PLACEHOLDER]"
        )
        added_locations += 1
        first_location = first_location or location
    home = first_location.public_id if first_location else None
    if home is None:
        home = fleet.locations()[0].public_id

    have_categories = {row.slug for row in fleet.categories()}
    added_categories = added_vehicles = 0
    policy = None
    year = clock.now().year
    for (
        name,
        slug,
        kind,
        seats,
        bags,
        transmission,
        fuel,
        daily,
        chauffeur,
        count,
        text,
    ) in CARS:
        if slug in have_categories:
            continue
        if policy is None:
            policy = pricing.create_policy(
                actor,
                name="Demo standard",
                deposit=Money(5_000_00),
                cancellation_rules=[
                    {"hours_before": 48, "refund_pct": 100},
                    {"hours_before": 24, "refund_pct": 50},
                    {"hours_before": 0, "refund_pct": 0},
                ],
            )
        category = fleet.create_category(
            actor,
            name=name,
            slug=slug,
            kind=kind,
            seats=seats,
            bags=bags,
            transmission=transmission,
            fuel=fuel,
            description=text,
        )
        added_categories += 1
        pricing.create_rate_plan(
            actor,
            category_id=category.public_id,
            policy_id=policy.public_id,
            name="Demo",
            daily=Money(daily * 100),
            chauffeur_daily=Money(chauffeur * 100),
        )
        for n in range(1, count + 1):
            fleet.add_vehicle(
                actor,
                category_id=category.public_id,
                home_location_id=home,
                registration_no=f"Dhaka Metro-GA {10 + added_categories}-{n:04d}",
                model_year=year - 3,
            )
            added_vehicles += 1
    set_up_site(refresh=refresh_home)
    return DemoResult(added_locations, added_categories, added_vehicles)
