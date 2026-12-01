"""Which tenant the current code runs for.

Phase 1 runs one company. Phase 2 (django-tenants) returns the schema name
of the current connection; callers already go through this function.
"""

SINGLE_TENANT = "default"


def current_tenant() -> str:
    return SINGLE_TENANT
