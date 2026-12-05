"""``/manage/`` views: resolve the actor, call a service, render plain data."""

from __future__ import annotations

from functools import wraps
from typing import Any, Protocol

from django.contrib.auth import views as auth_views
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from renten.rental.manage.dashboard import BUSINESS_TZ, DashboardService
from renten.rental.manage.navigation import sections_for
from renten.rental.staff.services import StaffActor, StaffService
from renten.shared.clock import Clock, SystemClock
from renten.shared.permissions import PermissionDenied

LOGIN_URL = "manage:login"  # a URL name; resolve_url() turns it into a path


class StaffView(Protocol):
    def __call__(
        self, request: HttpRequest, actor: StaffActor, /, *args: Any, **kwargs: Any
    ) -> HttpResponse: ...


def staff_only(view: StaffView) -> Any:
    """Sign-in for visitors; 403 for signed-in users who are not active staff
    members, or who lack the permission a service asks for."""

    @wraps(view)
    def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), LOGIN_URL)
        actor = StaffService(clock()).actor_for(request.user)
        if actor is None:
            raise DjangoPermissionDenied("not an active staff member")
        try:
            return view(request, actor, *args, **kwargs)
        except PermissionDenied as error:
            raise DjangoPermissionDenied(str(error)) from error

    return wrapper


def clock() -> Clock:
    """The time source for views; tests patch this."""
    return SystemClock()


def page(
    request: HttpRequest,
    actor: StaffActor,
    template: str,
    active: str,
    context: dict[str, Any],
) -> HttpResponse:
    return render(
        request,
        template,
        {
            "actor": actor,
            "sections": sections_for(actor),
            "active_section": active,
            "business_tz": BUSINESS_TZ,
            **context,
        },
    )


@require_GET
@staff_only
def dashboard(request: HttpRequest, actor: StaffActor) -> HttpResponse:
    data = DashboardService(clock()).build(actor)
    return page(request, actor, "manage/dashboard.html", "dashboard", {"d": data})


class LoginView(auth_views.LoginView):
    template_name = "manage/login.html"
    redirect_authenticated_user = True
    next_page = "manage:dashboard"


class LogoutView(auth_views.LogoutView):
    next_page = "manage:login"
