"""Storage for private files (KYC documents)."""

from django.core.files.storage import FileSystemStorage


class PrivateFileSystemStorage(FileSystemStorage):
    """A local directory that never yields a public URL.

    Private files are served only through a view that checks permission
    (signed URLs come with the KYC screens). Keep ``location`` outside
    MEDIA_ROOT and the web server's document roots.
    """

    def url(self, name: str | None) -> str:
        raise NotImplementedError("private files have no public URL")
