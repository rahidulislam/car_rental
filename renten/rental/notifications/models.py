from django.db import models


class SentEmail(models.Model):
    """One email per event: the outbox delivers at least once, so a repeated
    event finds its row and sends nothing."""

    event_id = models.UUIDField(unique=True)
    kind = models.CharField(max_length=40)
    booking_id = models.UUIDField()
    sent_at = models.DateTimeField()

    def __str__(self) -> str:
        return f"{self.kind} {self.event_id}"
