from __future__ import annotations

from typing import Any, ClassVar
from uuid import uuid4

from django.conf import settings
from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from renten.rental.accounts.domain import Language, MemberStatus, Role
from renten.shared.phones import normalise_phone


class UserManager(BaseUserManager["User"]):
    def create_user(
        self,
        phone: str,
        password: str | None = None,
        *,
        email: str = "",
        **extra: Any,
    ) -> User:
        user = self.model(
            phone=normalise_phone(phone),
            email=self.normalize_email(email).lower() if email else "",
            **extra,
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(
        self, phone: str, password: str | None = None, **extra: Any
    ) -> User:
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self.create_user(phone, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    """Someone who can sign in: staff now, customers once online booking has
    accounts. The phone number (E.164) is the login and must be unique; the
    email is optional and also signs in when set.

    ``is_staff`` and ``is_superuser`` only open the Django admin. Access to
    ``/manage/`` comes from a ``Membership`` and its role, never from Django
    groups or permissions (decisions.md, 2026-12-05)."""

    public_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    phone = models.CharField(max_length=20, unique=True)
    email = models.EmailField(blank=True, default="")
    name = models.CharField(max_length=150, blank=True, default="")
    preferred_language = models.CharField(
        max_length=2,
        choices=[(lang.value, lang.name.title()) for lang in Language],
        default=Language.BN,
    )
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(
        default=False, help_text="Can open the Django admin. Grants nothing else."
    )
    date_joined = models.DateTimeField(default=timezone.now)

    USERNAME_FIELD = "phone"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = []

    objects = UserManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                condition=~models.Q(email=""),
                name="accounts_user_unique_email",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    preferred_language__in=[lang.value for lang in Language]
                ),
                name="accounts_user_known_language",
            ),
        ]

    def __str__(self) -> str:
        return str(self.public_id)

    def get_full_name(self) -> str:
        """What staff screens and audit labels show: name, else email, else
        phone."""
        return self.name or self.email or self.phone

    def get_short_name(self) -> str:
        return self.get_full_name()

    def clean(self) -> None:
        super().clean()
        self.phone = normalise_phone(self.phone)
        self.email = self.email.strip().lower()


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
                name="accounts_membership_known_role",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=[s.value for s in MemberStatus]),
                name="accounts_membership_known_status",
            ),
        ]

    def __str__(self) -> str:
        return str(self.public_id)
