"""Role and consent based permission helpers for Medigurdian.

Every view that exposes elderly health data resolves access through the helpers
in this module.  There are exactly two ways to read someone's data:

1. You own it (``MedicineProfile.owner == request.user``), or
2. An **accepted** ``CareLink`` grants you the specific permission key.

Nothing else — not staff status, not URL guessing — grants access.
"""

from __future__ import annotations

from functools import wraps

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from .constants import Role


# ---------------------------------------------------------------------------
# Profiles
# ---------------------------------------------------------------------------
def get_profile(user):
    """Return the UserProfile for *user*, creating it when missing.

    ``accounts.signals`` creates the profile on user creation, but users created
    before the profile model existed (or via data imports) may not have one.
    """
    from .models import UserProfile

    if not user or not user.is_authenticated:
        return None
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile


def get_role(user):
    profile = get_profile(user) if user and user.is_authenticated else None
    return profile.role if profile else Role.ELDERLY


def has_role(user, *roles):
    return get_role(user) in roles


def user_display_name(user):
    if not user:
        return ""
    full = user.get_full_name().strip()
    return full or user.username


# ---------------------------------------------------------------------------
# Care links
# ---------------------------------------------------------------------------
def active_care_links_for(owner):
    """Accepted care links where *owner* shares their information."""
    from .models import CareLink

    return CareLink.objects.filter(owner=owner, status=CareLink.Status.ACCEPTED)


def people_who_can_view(owner, permission):
    """Users holding an accepted care link with *permission* for *owner*."""
    from django.contrib.auth.models import User

    user_ids = [
        link.member_id
        for link in active_care_links_for(owner)
        if link.has_permission(permission)
    ]
    return User.objects.filter(id__in=user_ids, is_active=True)


def can_view(actor, owner, permission):
    """Return True when *actor* may read *owner*'s data for *permission*."""
    if not actor or not actor.is_authenticated or not actor.is_active:
        return False
    if actor.pk == getattr(owner, "pk", None):
        return True
    return bool(owner and owner.is_active) and any(
        link.has_permission(permission) for link in active_care_links_for(owner).filter(member=actor)
    )


def get_accessible_owners(user, permission=None):
    """Owners whose data *user* can read (themselves first, then shared owners)."""
    from django.contrib.auth.models import User
    from .models import CareLink

    owners = {user.pk: user}
    links = CareLink.objects.filter(
        member=user, owner__is_active=True, status=CareLink.Status.ACCEPTED
    ).select_related("owner")
    for link in links:
        if permission is None or link.has_permission(permission):
            owners.setdefault(link.owner_id, link.owner)
    return list(owners.values())


def resolve_owner(request):
    """Resolve which *owner*'s data the current request is about.

    ``?owner=<user id>`` lets a family member or caregiver switch between the
    people who explicitly shared access with them. Fail closed on stale links.
    The caller still checks the permission for the requested section.
    """
    user = request.user
    values = request.GET.getlist("owner") + request.POST.getlist("owner")
    if not values or set(values) == {str(user.pk)}:
        return user
    if len(set(values)) == 1:
        from .models import CareLink
        raw = values[0]
        if raw.isascii() and raw.isdecimal() and len(raw) <= 10 and int(raw) <= 2147483647:
            link = CareLink.objects.select_related("owner").filter(
                member=user, owner_id=int(raw), owner__is_active=True,
                status=CareLink.Status.ACCEPTED,
            ).first()
            if link:
                return link.owner
    raise PermissionDenied("This shared profile is unavailable.")


# ---------------------------------------------------------------------------
# Decorators / mixins
# ---------------------------------------------------------------------------
def require_role(*roles):
    """Block access unless the user holds one of *roles* (or is superuser)."""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request)
            if request.user.is_superuser or has_role(request.user, *roles):
                return view_func(request, *args, **kwargs)
            raise PermissionDenied("You do not have the required role.")

        return _wrapped

    return decorator


def require_view(permission, owner_kwarg=None):
    """Guard a view with a care-link permission check.

    ``owner_kwarg`` names a URL kwarg that carries the owner id; otherwise
    ``resolve_owner(request)`` is used.
    """

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request)
            owner = _resolve_owner_from_kwargs(request, owner_kwarg, kwargs)
            if not can_view(request.user, owner, permission):
                messages.error(
                    request,
                    "You do not have permission to view this information.",
                )
                raise PermissionDenied(
                    "This information has not been shared with you."
                )
            request.owner = owner
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


def _resolve_owner_from_kwargs(request, owner_kwarg, kwargs):
    from django.contrib.auth.models import User

    if owner_kwarg and kwargs.get(owner_kwarg):
        owner = User.objects.filter(pk=kwargs[owner_kwarg], is_active=True).first()
        if not owner:
            raise PermissionDenied("This shared profile is unavailable.")
        return owner
    return resolve_owner(request)


def redirect_to_login(request):
    from django.conf import settings
    from django.urls import reverse
    from urllib.parse import urlencode

    url = reverse(settings.LOGIN_URL)
    return redirect(f"{url}?{urlencode({'next': request.get_full_path()})}")


def owner_context(request, owner):
    """Small dict injected into templates for shared-access banners."""
    return {
        "owner": owner,
        "is_viewing_shared": owner.pk != request.user.pk,
        "owner_display_name": user_display_name(owner),
    }
