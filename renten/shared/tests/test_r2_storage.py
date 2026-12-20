"""Public media on Cloudflare R2 (owner decision 2026-12-20)."""

from django.utils.module_loading import import_string

from renten.shared.storage import r2_storage

SETTINGS = r2_storage(
    account_id="acc123",
    bucket="renten-media",
    access_key_id="key",
    secret_access_key="secret",
    public_domain="photos.example.com",
)


def build() -> object:
    backend = import_string(SETTINGS["BACKEND"])
    return backend(**SETTINGS["OPTIONS"])


def test_writes_go_to_the_accounts_r2_endpoint() -> None:
    storage = build()
    assert storage.endpoint_url == "https://acc123.r2.cloudflarestorage.com"  # type: ignore[attr-defined]
    assert storage.bucket_name == "renten-media"  # type: ignore[attr-defined]
    assert storage.region_name == "auto"  # type: ignore[attr-defined]


def test_customers_get_plain_https_urls_on_the_public_domain() -> None:
    url = build().url("car-types/abc-1234.webp")  # type: ignore[attr-defined]
    assert url == "https://photos.example.com/car-types/abc-1234.webp"


def test_photos_are_cached_for_a_year_and_never_overwritten() -> None:
    storage = build()
    assert storage.file_overwrite is False  # type: ignore[attr-defined]
    assert storage.default_acl is None  # type: ignore[attr-defined]
    assert storage.get_object_parameters("x.webp")["CacheControl"] == (  # type: ignore[attr-defined]
        "public, max-age=31536000, immutable"
    )
