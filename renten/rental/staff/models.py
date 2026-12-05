from uuid import uuid4

from django.conf import settings
from django.db import models

from renten.rental.staff.domain import MemberStatus, Role


class Membership(models.Model):
    """A user working for this company in one role. Lives in the tenant
    schema in Phase 2, so the same user can hold a different role at each
    company."""

    public_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="membership"
    )
    role = models.CharField(
        max_length=20, choices=[(r.value, r.name.title()) for r in Role]
    )
    status = models.CharField(
        max_length=10,
        choices=[(s.value, s.name.title()) for s in MemberStatus],
        default=MemberStatus.ACTIVE,
    )
    created_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(role__in=[r.value for r in Role]),
                name="staff_membership_known_role",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=[s.value for s in MemberStatus]),
                name="staff_membership_known_status",
            ),
        ]

    def __str__(self) -> str:
        return str(self.public_id)
