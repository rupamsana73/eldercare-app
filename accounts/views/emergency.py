"""Emergency contacts and the SOS workflow."""

from __future__ import annotations

import logging

from django.contrib.auth import get_user_model
from django.db import transaction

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


def _locked_contacts(user):
    # Serialize even the first two simultaneous submissions for this owner.
    get_user_model().objects.select_for_update().only("pk").get(pk=user.pk)
    return list(_contacts_for(user).select_for_update())


def _place(user, contacts, chosen=None):
    ordered = [c for c in contacts if not chosen or c.pk != chosen.pk]
    if chosen:
        ordered.insert(chosen.priority - 1, chosen)
    changes = []
    for rank, contact in enumerate(ordered, 1):
        if contact.priority != rank or contact.is_primary != (rank == 1):
            contact.priority = rank
            contact.is_primary = rank == 1
            changes.append(contact)
    if changes:
        EmergencyContact.objects.filter(user=user).bulk_update(changes, ["priority", "is_primary"])


@login_required
@require_POST
@transaction.atomic
def save_emergency_contact(request):
    contacts = _locked_contacts(request.user)
    contact_id = request.POST.get("contact_id")
    instance = None
    if contact_id:
        instance = next((c for c in contacts if str(c.pk) == contact_id), None)
        if instance is None:
            raise PermissionDenied("You can only edit your own contacts.")
    form = EmergencyContactForm(request.POST, instance=instance, user=request.user)
    if form.is_valid():
        contact = form.save(commit=False)
        contact.user = request.user
        digits = "".join(filter(str.isdigit, contact.phone))
        duplicate = any(
            c.pk != contact.pk and c.name.strip().casefold() == contact.name.casefold()
            and "".join(filter(str.isdigit, c.phone)) == digits for c in contacts
        )
        if duplicate:
            form.add_error("phone", "This name and number are already saved. Edit the existing contact instead.")
        elif not instance and len(contacts) >= 10:
            form.add_error(None, "You already have 10 contacts. Edit an existing contact instead.")
    if not form.is_valid():
        # ModelForm may have changed the edit instance in memory.
        contacts = list(_contacts_for(request.user))
        return render(request, "emergency/emergency.html", {
            "owner": request.user, "can_manage": True, "contacts": contacts,
            "primary": contacts[0] if contacts else None,
            "secondary": contacts[1] if len(contacts) > 1 else None,
            "profile": get_profile(request.user), "form": form, "page_title": "Emergency",
        }, status=400)
    contact.save()
    # Refresh flags after the model hook, before applying the requested order.
    _place(request.user, list(_contacts_for(request.user)), contact)
    audit.log(request, "emergency_updated", target=f"emergency_contact:{contact.pk}",
              detail="Updated contact" if instance else "Added contact")
    messages.success(request, f"{contact.name} was {'updated' if instance else 'saved'} as contact #{contact.priority}.")
    return redirect(reverse("emergency") + f"#contact-{contact.pk}")


@login_required
@require_POST
@transaction.atomic
def delete_emergency_contact(request, contact_id):
    contacts = _locked_contacts(request.user)
    contact = get_object_or_404(EmergencyContact, pk=contact_id, user=request.user)
    name = contact.name
    contact.delete()
    _place(request.user, [c for c in contacts if c.pk != contact_id])
    messages.success(request, f"{name} was removed from your emergency contacts.")
    return redirect("emergency")


@login_required
@require_POST
@transaction.atomic
def make_primary(request, contact_id):
    contacts = _locked_contacts(request.user)
    contact = get_object_or_404(EmergencyContact, pk=contact_id, user=request.user)
    if contact.priority != 1:
        EmergencyContact.objects.filter(pk=contact.pk).update(priority=1, updated_at=timezone.now())
        contact.priority = 1
    _place(request.user, contacts, contact)
    messages.success(request, f"{contact.name} is now your first contact.")
    return redirect(reverse("emergency") + f"#contact-{contact.pk}")


@login_required
@require_POST
def sos_start(request):
    """Record that the user opened the SOS flow.

    Mediguardian does **not** contact emergency services itself. This endpoint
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
                "They opened the emergency screen in Mediguardian. No call has been "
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
                "Your care circle has been alerted in Mediguardian. "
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
