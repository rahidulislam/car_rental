"""Sending customer emails. Templates come in the customer's language;
links go to the public site at ``RENTEN_SITE_URL``."""

from __future__ import annotations

import logging
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import IntegrityError, connection, transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation

from renten.rental.bookings.links import (
    LIST_LINK_DAYS,
    booking_token,
    bookings_list_token,
)
from renten.rental.bookings.services import booking_notice
from renten.rental.customers.services import CustomerService
from renten.shared.clock import Clock
from renten.shared.formatting import format_taka

from .models import SentEmail

logger = logging.getLogger(__name__)

BOOKING_CONFIRMED = "booking_confirmed"
BOOKINGS_LINK = "bookings_link"
# One My bookings link per customer in this window, so the form cannot be
# used to flood someone's inbox.
LINK_EVERY = timedelta(minutes=5)


def booking_url(booking_id: UUID, language: str) -> str:
    """The customer's own booking page, opened by a signed link."""
    with translation.override(language):
        path = reverse("storefront:booking", args=[booking_token(booking_id)])
    site: str = settings.RENTEN_SITE_URL
    return site.rstrip("/") + path


class NotificationService:
    def __init__(self, clock: Clock) -> None:
        self.clock = clock

    @transaction.atomic
    def booking_confirmed(self, event_id: UUID, booking_id: UUID) -> bool:
        """Email the customer that their booking is confirmed. Returns
        whether an email went out: not for a repeated event or a customer
        without an email address. If sending fails the row is rolled back
        and the outbox retries."""
        notice = booking_notice(booking_id)
        if not notice.customer_email:
            return False
        try:
            with transaction.atomic():
                SentEmail.objects.create(
                    event_id=event_id,
                    kind=BOOKING_CONFIRMED,
                    about_id=booking_id,
                    sent_at=self.clock.now(),
                )
        except IntegrityError:
            return False  # already sent for this event
        language = notice.customer_language or settings.RENTEN_SITE_LANGUAGE
        context = {
            "notice": notice,
            "company_name": settings.RENTEN_COMPANY_NAME,
            "company_phone": settings.RENTEN_COMPANY_PHONE,
            "url": booking_url(booking_id, language),
            "payable": format_taka(notice.quote.payable),
            "deposit": format_taka(notice.quote.deposit),
        }
        with (
            translation.override(language),
            timezone.override(settings.RENTEN_TIME_ZONE),
        ):
            subject = render_to_string(
                "notifications/email/booking_confirmed_subject.txt", context
            ).strip()
            text = render_to_string(
                "notifications/email/booking_confirmed.txt", context
            )
            html = render_to_string(
                "notifications/email/booking_confirmed.html", context
            )
        message = EmailMultiAlternatives(subject, text, to=[notice.customer_email])
        message.attach_alternative(html, "text/html")
        message.send()
        logger.info("sent %s for booking %s", BOOKING_CONFIRMED, notice.ref)
        return True

    @transaction.atomic
    def bookings_link(self, event_id: UUID, customer_id: UUID) -> bool:
        """Email a My bookings link to the address on file. At most one per
        customer every ``LINK_EVERY``; returns whether one went out."""
        email, language = CustomerService(self.clock).contact_email(customer_id)
        now = self.clock.now()
        # Outbox workers may run in parallel: hold a per-customer lock until
        # this transaction ends, so two requests can't both pass the check.
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                [f"{BOOKINGS_LINK}:{customer_id}"],
            )
        if (
            not email
            or SentEmail.objects.filter(
                kind=BOOKINGS_LINK, about_id=customer_id, sent_at__gt=now - LINK_EVERY
            ).exists()
        ):
            return False
        try:
            with transaction.atomic():
                SentEmail.objects.create(
                    event_id=event_id,
                    kind=BOOKINGS_LINK,
                    about_id=customer_id,
                    sent_at=now,
                )
        except IntegrityError:
            return False
        language = language or settings.RENTEN_SITE_LANGUAGE
        with translation.override(language):
            path = reverse("storefront:my_bookings", args=[bookings_list_token(email)])
        site: str = settings.RENTEN_SITE_URL
        context = {
            "url": site.rstrip("/") + path,
            "days": LIST_LINK_DAYS,
            "company_name": settings.RENTEN_COMPANY_NAME,
        }
        template = "notifications/email/bookings_link"
        with translation.override(language):
            subject = render_to_string(f"{template}_subject.txt", context).strip()
            text = render_to_string(f"{template}.txt", context)
        EmailMultiAlternatives(subject, text, to=[email]).send()
        return True
