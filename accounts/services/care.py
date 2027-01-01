"""Care circle: invitations, acceptance, permission changes and revocation."""

from __future__ import annotations

import logging
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from accounts import constants
from accounts.models import CareInvitation, CareLink, Notification

from . import audit, notifications

logger = logging.getLogger(__name__)


def link_queryset_for(owner):
    return CareLink.objects.filter(owner=owner).select_related("member", "member__profile")


def accepted_members(owner):
    return CareLink.objects.filter(
        owner=owner, status=CareLink.Status.ACCEPTED
    ).select_related("member")


def invite(owner, **kwargs):
    invitation = _save_invitation(owner, **kwargs)
    invitation.email_status = _send_invitation_email(invitation)
    return invitation


@transaction.atomic
def _save_invitation(
    owner,
    *,
    email,
    role=constants.Role.FAMILY,
    relationship="",
    permissions=None,
    message="",
    invited_by=None,
):
    """Create (or refresh) an invitation before contacting the email provider."""
    email = (email or "").strip().lower()
    if not email:
        raise ValidationError("An email address is required.")
    if owner.email and email == owner.email.lower():
        raise ValidationError("You cannot invite your own email address.")

    existing_member = (
        CareLink.objects.filter(owner=owner, member__email__iexact=email)
        .exclude(status=CareLink.Status.REVOKED)
        .first()
    )
    if existing_member:
        raise ValidationError("This person is already part of your care circle.")

    permissions = list(permissions or constants.DEFAULT_SHARED_PERMISSIONS)
    invitation = CareInvitation.objects.filter(
        owner=owner, email__iexact=email, status=CareLink.Status.PENDING
    ).first()
    if invitation:
        invitation.role = role
        invitation.relationship = relationship
        invitation.permissions = permissions
        invitation.message = message
        invitation.expires_at = timezone.now() + timedelta(days=7)
        invitation.save()
    else:
        invitation = CareInvitation.objects.create(
            owner=owner,
            email=email,
            role=role,
            relationship=relationship,
            permissions=permissions,
            message=message,
            created_by=invited_by or owner,
        )

    audit.log(
        None,
        "care_invited",
        user=invited_by or owner,
        target=f"invitation:{invitation.pk}",
        detail=f"Invited {email} as {role}",
    )
    return invitation


def _send_invitation_email(invitation):
    from django.conf import settings
    from http.client import HTTPSConnection
    import json

    base = f"{getattr(settings, 'SITE_PROTOCOL', 'https')}://{getattr(settings, 'SITE_DOMAIN', 'localhost')}"
    base = settings.CARE_PUBLIC_URL.rstrip("/") or base
    url = f"{base}{reverse('care_accept', args=[invitation.token])}"
    owner_name = invitation.owner.get_full_name() or invitation.owner.username
    body = (
        f"{owner_name} invited you to join their Mediguardian care circle "
        f"as a {invitation.get_role_display().lower()}.\n\n"
        f"{('Message: ' + invitation.message + chr(10) + chr(10)) if invitation.message else ''}"
        f"Review your invitation here (expires {invitation.expires_at:%d %b %Y}):\n{url}\n\n"
        "If you were not expecting this email you can ignore it."
    )
    key = settings.BREVO_API_KEY.strip()
    sender = settings.BREVO_SENDER_EMAIL.strip()
    try:
        if key and sender:
            payload = {
                "sender": {"name": "Mediguardian", "email": sender},
                "to": [{"email": invitation.email}],
                "subject": "Your Mediguardian Care Circle invitation",
                "textContent": body,
            }
            connection = HTTPSConnection("api.brevo.com", timeout=8)
            try:
                connection.request("POST", "/v3/smtp/email", body=json.dumps(payload),
                                   headers={"api-key": key, "Content-Type": "application/json"})
                response = connection.getresponse()
                if response.status == 201 and json.loads(response.read()).get("messageId"):
                    return "accepted"
                logger.warning("Care email rejected, HTTP %s", response.status)
                return "failed"
            finally:
                connection.close()
        if key or sender or settings.EMAIL_BACKEND.endswith(("console.EmailBackend", "dummy.EmailBackend")) or (
            settings.EMAIL_BACKEND.endswith("smtp.EmailBackend") and settings.EMAIL_HOST == "localhost"
        ):
            return "unconfigured"
        from django.core.mail import send_mail
        result = send_mail(
            subject="Your Mediguardian Care Circle invitation",
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[invitation.email],
            fail_silently=False,
        )
        return "accepted" if result == 1 else "failed"
    except Exception as exc:
        logger.warning("Care email delivery unconfirmed (%s)", type(exc).__name__)
        return "unknown"


def get_invitation(token):
    return (
        CareInvitation.objects.filter(token=token)
        .select_related("owner", "owner__profile")
        .first()
    )


@transaction.atomic
def accept_invitation(token, user):
    """Turn a valid invitation into an accepted CareLink for *user*."""
    invitation = get_invitation(token)
    if invitation is None:
        raise ValidationError("This invitation link is not valid.")
    if not invitation.is_pending:
        raise ValidationError("This invitation has expired or was already used.")
    if invitation.owner_id == user.pk:
        raise ValidationError("You cannot accept your own invitation.")

    link, _ = CareLink.objects.update_or_create(
        owner=invitation.owner,
        member=user,
        defaults={
            "relationship": invitation.relationship,
            "status": CareLink.Status.ACCEPTED,
            "permissions": list(invitation.permissions or constants.DEFAULT_SHARED_PERMISSIONS),
            "invited_by": invitation.owner,
            "accepted_at": timezone.now(),
            "revoked_at": None,
        },
    )

    profile = getattr(user, "profile", None)
    if profile and invitation.role in dict(constants.Role.choices):
        profile.role = invitation.role
        profile.save(update_fields=["role"])

    invitation.mark_accepted(user)
    notifications.notify(
        invitation.owner,
        title="Care invitation accepted",
        message=(
            f"{user.get_full_name() or user.username} accepted your invitation "
            "and can now see the information you shared."
        ),
        url=reverse("care_circle"),
        notification_type=constants.NotificationType.CARE_ACCEPTED.value,
        email=True,
    )
    audit.log(
        None,
        "care_accepted",
        user=user,
        target=f"care_link:{link.pk}",
        target_user=invitation.owner,
        detail=f"Accepted invitation from {invitation.owner.username}",
    )
    return link


@transaction.atomic
def update_permissions(link, permissions):
    allowed = constants.READ_ONLY_PERMISSIONS
    link.permissions = [p for p in permissions if p in allowed]
    link.save(update_fields=["permissions", "updated_at"])
    if not link.has_permission(constants.Permission.RECEIVE_ALERTS):
        _clear_alerts(link)
    return link


@transaction.atomic
def revoke(link, *, actor=None):
    link.revoke()
    _clear_alerts(link)
    notifications.notify(
        link.member,
        title="Care access revoked",
        message=(
            f"{link.owner.get_full_name() or link.owner.username} removed your access "
            "to their Mediguardian information."
        ),
        notification_type=constants.NotificationType.CARE_ACCEPTED.value,
    )
    audit.log(
        None,
        "care_revoked",
        user=actor or link.owner,
        target=f"care_link:{link.pk}",
        target_user=link.member,
        detail="Care access revoked",
    )
    return link


def pending_invitations(owner):
    return CareInvitation.objects.filter(
        owner=owner, status=CareLink.Status.PENDING, expires_at__gt=timezone.now()
    )


def shared_owners_for(member):
    """Owners who have accepted links with *member* (for the owner switcher)."""
    return [
        link.owner
        for link in CareLink.objects.filter(
            member=member, status=CareLink.Status.ACCEPTED
        ).select_related("owner", "owner__profile")
    ]


def find_user_by_email(email):
    return User.objects.filter(email__iexact=(email or "").strip()).first()


__all__ = [
    "accept_invitation",
    "accepted_members",
    "find_user_by_email",
    "get_invitation",
    "invite",
    "link_queryset_for",
    "pending_invitations",
    "revoke",
    "shared_owners_for",
    "update_permissions",
]

__all__ += ["Notification"]


def _clear_alerts(link):
    link.member.notifications.filter(care_key__startswith=f"family:{link.pk}:").delete()
