"""Template context shared by every page."""

from django.conf import settings

from . import constants
from .permissions import get_role, user_display_name


def medigurdian_branding(request):
    user = getattr(request, "user", None)
    shared_owners = []
    pending_invites = 0
    unread = 0

    if user is not None and user.is_authenticated:
        from .models import CareInvitation, CareLink, Notification
        from .permissions import active_care_links_for

        shared_owners = [
            link.owner
            for link in CareLink.objects.filter(
                member=user, status=CareLink.Status.ACCEPTED
            ).select_related("owner", "owner__profile")
        ]
        if get_role(user) == constants.Role.ELDERLY or user.is_superuser:
            pending_invites = CareInvitation.objects.filter(
                owner=user, status=CareLink.Status.PENDING
            ).count()
        unread = Notification.objects.filter(user=user, is_read=False).count()
        _ = active_care_links_for(user)

    return {
        "BRAND_NAME": constants.BRAND_NAME,
        "BRAND_TAGLINE": constants.BRAND_TAGLINE,
        "MEDIGURDIAN_ROLE": get_role(user) if user and user.is_authenticated else None,
        "MEDIGURDIAN_USER_NAME": user_display_name(user) if user and user.is_authenticated else "",
        "GOOGLE_AUTH_ENABLED": getattr(settings, "GOOGLE_AUTH_ENABLED", False),
        "SHARED_OWNERS": shared_owners,
        "PENDING_INVITE_COUNT": pending_invites,
        "UNREAD_NOTIFICATION_COUNT": unread,
        "DEBUG_MODE": settings.DEBUG,
        "SHOW_AI_ASSISTANT": bool(getattr(settings, "AI_ENABLED", True)),
    }
