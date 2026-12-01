"""Storage for private files (KYC documents)."""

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
