"""Storage settings: private files (KYC documents) and public media on
Cloudflare R2."""

from typing import Any

from django.core.files.storage import FileSystemStorage


class PrivateFileSystemStorage(FileSystemStorage):
    """A local directory that never yields a public URL.

    Private files are served only through a view that checks permission
    (signed URLs come with the KYC screens). Keep ``location`` outside
    MEDIA_ROOT and the web server's document roots.
    """

    def __init__(self, **kwargs: Any) -> None:
        # Owner-only by default: other users on the host must not read IDs.
        kwargs.setdefault("file_permissions_mode", 0o600)
        kwargs.setdefault("directory_permissions_mode", 0o700)
        super().__init__(**kwargs)

    def url(self, name: str | None) -> str:
        raise NotImplementedError("private files have no public URL")


def r2_storage(
    *,
    account_id: str,
    bucket: str,
    access_key_id: str,
    secret_access_key: str,
    public_domain: str,
) -> dict[str, Any]:
    """A ``STORAGES`` entry for public media in a Cloudflare R2 bucket
    (owner decision 2026-12-20), through django-storages' S3 backend.

    Files are written with the R2 API keys and read by customers from
    ``public_domain`` (the bucket's custom domain or its r2.dev address), so
    URLs carry no signature and can be cached. Uploads always get new names,
    so a year-long cache is safe and an existing file is never overwritten.
    """
    return {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": bucket,
            "endpoint_url": f"https://{account_id}.r2.cloudflarestorage.com",
            "access_key": access_key_id,
            "secret_key": secret_access_key,
            "region_name": "auto",  # R2 has no regions
            "signature_version": "s3v4",
            "custom_domain": public_domain,
            "url_protocol": "https:",
            "querystring_auth": False,
            "default_acl": None,  # R2 has no object ACLs
            "file_overwrite": False,
            "object_parameters": {
                "CacheControl": "public, max-age=31536000, immutable"
            },
        },
    }
