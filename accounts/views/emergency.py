"""Emergency contacts and the SOS workflow."""

from __future__ import annotations

import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from accounts import constants
from accounts.forms import EmergencyContactForm
from accounts.models import EmergencyContact
from accounts.permissions import can_view, get_profile, resolve_owner
from accounts.services import audit, notifications

logger = logging.getLogger(__name__)


def _contacts_for(owner):
    return EmergencyContact.objects.filter(user=owner).order_by("priority", "id")


@login_required
@require_GET
def emergency(request):
    """Emergency screen: contacts, medical info and honest SOS instructions."""
    owner = resolve_owner(request)
    if not can_view(request.user, owner, constants.Permission.VIEW_EMERGENCY.value):
        messages.error(request, "That emergency information has not been shared with you.")
        return redirect("dashboard")

    contacts = list(_contacts_for(owner))
    profile = get_profile(owner)
    return render(
        request,
        "emergency/emergency.html",
        {
            "owner": owner,
            "is_viewing_shared": owner.pk != request.user.pk,
            "can_manage": owner.pk == request.user.pk,
            "contacts": contacts,
            "primary": contacts[0] if contacts else None,
            "secondary": contacts[1] if len(contacts) > 1 else None,
            "profile": profile,
            "form": EmergencyContactForm(user=owner),
            "page_title": "Emergency",
        },
    )


@login_required
@require_POST
def save_emergency_contact(request):
    """Create or update a contact (legacy ``/save-emergency/`` endpoint)."""
    contact_id = request.POST.get("contact_id")
    instance = None
    if contact_id:
        instance = get_object_or_404(EmergencyContact, pk=contact_id)
        if instance.user_id != request.user.pk:
            raise PermissionDenied("You can only edit your own contacts.")
    form = EmergencyContactForm(request.POST, instance=instance, user=request.user)
    if not form.is_valid():
        contacts = list(_contacts_for(request.user))
        return render(
            request,
            "emergency/emergency.html",
            {
                "owner": request.user,
                "can_manage": True,
                "contacts": contacts,
                "primary": contacts[0] if contacts else None,
                "secondary": contacts[1] if len(contacts) > 1 else None,
                "profile": get_profile(request.user),
                "form": form,
                "page_title": "Emergency",
            },
            status=400,
        )
    contact = form.save(commit=False)
    contact.user = request.user
    _ensure_priority_is_free(contact)
    contact.save()
    EmergencyContact.sync_primary_flag(request.user)
    audit.log(
        request,
        "emergency_updated",
        target=f"emergency_contact:{contact.pk}",
        detail=f"Saved contact {contact.name}",
    )
    messages.success(request, f"Emergency contact {contact.name} saved.")
    return redirect("emergency")


def _ensure_priority_is_free(contact):
    """If the chosen priority is taken, push the existing contact down."""
    clash = (
        EmergencyContact.objects.filter(user=contact.user, priority=contact.priority)
        .exclude(pk=contact.pk)
        .first()
    )
    if clash:
        taken = {
            value
            for value in EmergencyContact.objects.filter(user=contact.user).values_list(
                "priority", flat=True
            )
        }
        taken.discard(contact.priority)
        next_free = 1
        while next_free in taken:
            next_free += 1
        clash.priority = next_free
        clash.save(update_fields=["priority", "updated_at"])


@login_required
@require_POST
def delete_emergency_contact(request, contact_id):
    contact = get_object_or_404(EmergencyContact, pk=contact_id, user=request.user)
    name = contact.name
    contact.delete()
    EmergencyContact.sync_primary_flag(request.user)
    messages.success(request, f"{name} was removed from your emergency contacts.")
    return redirect("emergency")


@login_required
@require_POST
def make_primary(request, contact_id):
    contact = get_object_or_404(EmergencyContact, pk=contact_id, user=request.user)
    others = EmergencyContact.objects.filter(user=request.user).exclude(pk=contact.pk)
    for other in others:
        if other.priority <= contact.priority:
            other.priority += 1
            other.save(update_fields=["priority", "updated_at"])
    contact.priority = 1
    contact.save(update_fields=["priority", "updated_at"])
    EmergencyContact.sync_primary_flag(request.user)
    messages.success(request, f"{contact.name} is now your first contact.")
    return redirect("emergency")


@login_required
@require_POST
def sos_start(request):
    """Record that the user opened the SOS flow.

    Medigurdian does **not** contact emergency services itself. This endpoint
    creates an audit entry and an in-app notification for care members so the
    UI can state exactly what happened.
    """
    from accounts.permissions import people_who_can_view

    audit.log(request, "suspicious", detail="SOS flow opened from the emergency page")
    recipients = people_who_can_view(
        request.user, constants.Permission.RECEIVE_ALERTS.value
    )
    for member in recipients:
        notifications.notify(
            member,
            title=f"SOS opened by {request.user.get_full_name() or request.user.username}",
            message=(
                "They opened the emergency screen in Medigurdian. No call has been "
                "placed automatically — please try to reach them."
            ),
            notification_type=constants.NotificationType.SYSTEM.value,
            email=True,
        )
    return JsonResponse(
        {
            "success": True,
            "notified": len(recipients),
            "message": (
                "Your care circle has been alerted in Medigurdian. "
                "No call was placed automatically — tap a contact to call them now."
                if recipients
                else "No care members are linked yet, so nobody was alerted. "
                "Please call your contact using the button below."
            ),
            "contacts": [
                {"name": c.name, "phone": c.phone, "tel": f"tel:{c.phone}"}
                for c in _contacts_for(request.user)
            ],
            "timestamp": timezone.localtime().strftime("%d %b %Y, %I:%M %p"),
            "emergency_numbers": [{"label": "Emergency (112)", "tel": "tel:112"},
                                  {"label": "Ambulance (108)", "tel": "tel:108"}],
        }
    )


@login_required
@require_GET
def quick_call(request):
    owner = resolve_owner(request)
    if not can_view(request.user, owner, constants.Permission.VIEW_EMERGENCY.value):
        return redirect("dashboard")
    return render(
        request,
        "emergency/quick_call.html",
        {
            "contacts": _contacts_for(owner),
            "owner": owner,
            "can_manage": owner.pk == request.user.pk,
            "page_title": "One-tap call",
        },
    )
