"""Care circle: invites, permission management and revocation."""

from __future__ import annotations

import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from accounts import constants
from accounts.forms import CareInviteForm, CarePermissionsForm
from accounts.models import CareInvitation, CareLink
from accounts.permissions import get_profile, require_role
from accounts.services import care as care_service

logger = logging.getLogger(__name__)


@login_required
@require_GET
def care_circle(request):
    """Owner view: who has access, what they can see, pending invitations."""
    links = list(care_service.link_queryset_for(request.user).filter(status=CareLink.Status.ACCEPTED))
    invitations = list(care_service.pending_invitations(request.user))
    return render(
        request,
        "care/care_circle.html",
        {
            "links": links,
            "invitations": invitations,
            "form": CareInviteForm(),
            "permission_labels": constants.PERMISSION_LABELS,
            "role": get_profile(request.user).role,
            "page_title": "Care circle",
        },
    )


@login_required
@require_POST
def invite_member(request):
    form = CareInviteForm(request.POST)
    if not form.is_valid():
        messages.error(
            request,
            " ".join(error for errors in form.errors.values() for error in errors),
        )
        return redirect("care_circle")
    try:
        invitation = care_service.invite(
            request.user,
            email=form.cleaned_data["email"],
            role=form.cleaned_data["role"],
            relationship=form.cleaned_data["relationship"],
            permissions=form.cleaned_data["permissions"],
            message=form.cleaned_data["message"],
        )
    except ValidationError as exc:
        messages.error(request, exc.messages[0] if exc.messages else str(exc))
        return redirect("care_circle")
    if invitation.email_status == "accepted":
        messages.success(request, f"Invitation queued for {invitation.email}. Ask them to check their inbox and spam folder.")
    else:
        reason = {
            "unconfigured": "Email delivery is not set up.",
            "failed": "The email provider declined the request.",
        }.get(invitation.email_status, "Email delivery could not be confirmed.")
        messages.warning(request, f"Invitation saved. {reason} Copy the private link below and share it only with the invitee.")
    return redirect("care_circle")


@login_required
@require_http_methods(["GET", "POST"])
def accept_invitation(request, token):
    """Invitation landing page (requires an account so access can be tied to it)."""
    invitation = care_service.get_invitation(token)
    if invitation is None:
        messages.error(request, "That invitation link is not valid.")
        return redirect("dashboard")
    if not invitation.is_pending:
        messages.error(request, "That invitation has expired or was already used.")
        return redirect("dashboard")

    if request.method == "POST":
        if (request.user.email or "").lower() != invitation.email.lower():
            # Do not silently grant access to any signed-in account.
            messages.error(
                request,
                f"This invitation was sent to {invitation.email}. "
                "Please sign in with that email address to accept it.",
            )
            return redirect("account_login")
        try:
            care_service.accept_invitation(token, request.user)
        except ValidationError as exc:
            messages.error(request, exc.messages[0] if exc.messages else str(exc))
            return redirect("dashboard")
        messages.success(
            request,
            f"You can now see the information {invitation.owner.get_full_name() or invitation.owner.username} shared.",
        )
        return redirect("dashboard")

    return render(
        request,
        "care/accept_invitation.html",
        {
            "invitation": invitation,
            "permissions": invitation.permissions or [],
            "permission_items": [
                (key, constants.PERMISSION_LABELS.get(key, key))
                for key in (invitation.permissions or [])
            ],
            "permission_labels": constants.PERMISSION_LABELS,
            "email_matches": (request.user.email or "").lower() == invitation.email.lower(),
            "page_title": "Care invitation",
        },
    )


@login_required
@require_POST
def update_link_permissions(request, link_id):
    link = get_object_or_404(CareLink, pk=link_id)
    if link.owner_id != request.user.pk:
        raise PermissionDenied("Only the person sharing information can change this.")
    form = CarePermissionsForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Please choose valid permissions.")
        return redirect("care_circle")
    care_service.update_permissions(link, form.cleaned_data["permissions"])
    messages.success(request, f"Access for {link.member.username} updated.")
    return redirect("care_circle")


@login_required
@require_POST
def revoke_access(request, link_id):
    link = get_object_or_404(CareLink, pk=link_id)
    if link.owner_id != request.user.pk and link.member_id != request.user.pk:
        raise PermissionDenied("You cannot change this care link.")
    care_service.revoke(link, actor=request.user)
    messages.success(request, "Access revoked immediately.")
    return redirect("care_circle")


@login_required
@require_POST
def cancel_invitation(request, invitation_id):
    invitation = get_object_or_404(CareInvitation, pk=invitation_id, owner=request.user)
    invitation.status = CareLink.Status.REVOKED
    invitation.save(update_fields=["status"])
    messages.success(request, "Invitation cancelled.")
    return redirect("care_circle")


@login_required
@never_cache
@require_GET
def care_hub(request):
    """Helper view: the people whose data the signed-in user can see."""
    from django.utils import timezone
    from accounts.services import doses
    from accounts.models import MedicineDoseLog, DOSE_GRACE_HOURS
    from datetime import timedelta

    shared_links = list(CareLink.objects.filter(
        member=request.user, owner__is_active=True, status=CareLink.Status.ACCEPTED
    ).select_related("owner"))
    allowed = {link.owner_id: link for link in shared_links
               if link.has_permission("view_medicines") and link.has_permission("view_adherence")}
    today = timezone.localdate()
    for link in allowed.values():
        if request.GET.get("refresh") != str(today):
            doses.generate_for_user(link.owner, days_ahead=0)
        link.today = []
        link.taken = 0
    now = timezone.now()
    for dose in MedicineDoseLog.objects.filter(user_id__in=allowed.keys(), date=today).select_related(
            "medicine").order_by("scheduled_time"):
        link = allowed[dose.user_id]
        link.today.append(dose)
        if dose.status == constants.DoseStatus.TAKEN:
            link.taken += 1
        elif dose.status == constants.DoseStatus.PENDING and dose.scheduled_datetime < now - timedelta(hours=DOSE_GRACE_HOURS):
            dose.status = constants.DoseStatus.MISSED.label

    return render(
        request,
        "care/family_cards.html" if request.GET.get("refresh") else "care/care_hub.html",
        {"shared_links": shared_links, "page_title": "People I care for"},
    )


# Family/caregiver-only entry point
care_members_only = login_required(
    require_role(constants.Role.FAMILY, constants.Role.CAREGIVER)(care_hub)
)
