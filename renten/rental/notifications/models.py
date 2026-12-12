from django.db import models


class SentEmail(models.Model):
    """One email per event: the outbox delivers at least once, so a repeated
    event finds its row and sends nothing."""

    event_id = models.UUIDField(unique=True)
    kind = models.CharField(max_length=40)
    about_id = models.UUIDField()  # the booking's or customer's public ID
    sent_at = models.DateTimeField()

    class Meta:
        indexes = [
            models.Index(
                fields=["kind", "about_id", "sent_at"], name="notif_kind_about_sent"
            )
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.event_id}"
