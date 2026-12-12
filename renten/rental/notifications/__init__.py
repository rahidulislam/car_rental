"""Notifications to customers (FR-12): the booking confirmation email.

Reacts to outbox events; reads bookings only through their services. SMS
comes later, once the owner picks an SMS gateway.
"""
