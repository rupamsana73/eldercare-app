"""Public pages, authentication entry points and the dashboard."""

from __future__ import annotations

import json
import logging
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout as auth_logout
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts import constants
from accounts.forms import AssistantQuestionForm
from accounts.models import Medicine
from accounts.permissions import get_profile, get_role, resolve_owner
from accounts.services import audit, dashboard as dashboard_service, doses

logger = logging.getLogger(__name__)


@require_GET
def home(request):
    """Marketing / entry page — shows the dashboard link for signed-in users."""
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "home.html")


@require_GET
def login_view(request):
    """Legacy URL kept for bookmarks: allauth owns the real login page."""
    next_url = request.GET.get("next")
    if not next_url or not url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect("account_login")
    return redirect(f"{reverse('account_login')}?{urlencode({'next': next_url})}")


@require_GET
def signup_view(request):
    return redirect("account_signup")


@require_http_methods(["GET", "POST"])
def logout_view(request):
    """Explicit, CSRF-protected logout (GET shows a confirmation page)."""
    if request.method == "POST":
        audit.log(request, "logout")
        auth_logout(request)
        messages.success(request, "You have been signed out.")
        return redirect("home")
    if not request.user.is_authenticated:
        return redirect("home")
    return render(request, "auth/logout_confirm.html")


@login_required
@require_GET
def dashboard(request):
    """The smart dashboard — all figures come from the database."""
    owner = resolve_owner(request)
    if owner.pk != request.user.pk:
        from accounts.permissions import can_view

        if not can_view(request.user, owner, constants.Permission.VIEW_MEDICINES.value):
            messages.error(request, "You do not have access to that dashboard.")
            return redirect("dashboard")

    doses.generate_for_user(owner, days_ahead=1)
    from accounts.family import photo_ids
    context = dashboard_service.build_dashboard(owner)
    context["photo_ids"] = photo_ids(request.user, owner)
    if owner.pk != request.user.pk:
        if not can_view(request.user, owner, constants.Permission.VIEW_HEALTH.value):
            context["health_records"] = []
            context["activity"] = []
        if not can_view(request.user, owner, constants.Permission.VIEW_EMERGENCY.value):
            context["emergency_contacts"] = []
        # The dashboard includes adherence metrics and dose history; require
        # explicit consent rather than exposing them with schedule-only access.
        if not can_view(request.user, owner, constants.Permission.VIEW_ADHERENCE.value):
            messages.error(request, "Adherence access is required to view this dashboard.")
            return redirect("dashboard")
    context.update(
        {
            "owner": owner,
            "is_viewing_shared": owner.pk != request.user.pk,
            "profile": get_profile(request.user),
            "role": get_role(request.user),
            "can_manage": owner.pk == request.user.pk,
            "assistant_form": AssistantQuestionForm(),
            "page_title": "Dashboard",
        }
    )
    return render(request, "dashboard.html", context)


@login_required
@require_GET
def smart_dashboard(request):
    """Backwards-compatible alias for the old ``/smart-dashboard/`` URL."""
    return redirect("dashboard")


@login_required
@require_http_methods(["GET", "POST"])
def onboarding(request):
    """One-time role selection after sign-up (also reachable later)."""
    profile = get_profile(request.user)
    if request.method == "POST":
        role = request.POST.get("role")
        if role not in dict(constants.Role.choices) or (role == constants.Role.ADMIN.value and not request.user.is_staff):
            messages.error(request, "Please choose one of the options.")
        else:
            profile.role = role
            profile.save(update_fields=["role"])
            messages.success(request, "Thank you — your account is ready.")
            return redirect("dashboard")
    return render(
        request,
        "auth/onboarding.html",
        {"profile": profile, "roles": constants.Role.choices},
    )


@login_required
@require_GET
def export_data(request):
    """Download a JSON copy of the user's own Mediguardian data."""
    from accounts.models import (
        EmergencyContact,
        HealthRecord,
        Medicine,
        MedicineDoseLog,
        MedicalProfile,
    )

    payload = {
        "account": {
            "username": request.user.username,
            "email": request.user.email,
            "name": request.user.get_full_name(),
            "role": get_role(request.user),
        },
        "medicines": [
            {
                "name": m.name,
                "dosage": m.dosage_display,
                "frequency": m.frequency_type,
                "times": [t.strftime("%H:%M") for t in m.schedule_times],
                "start_date": m.start_date.isoformat() if m.start_date else None,
                "end_date": m.end_date.isoformat() if m.end_date else None,
                "status": m.status,
                "food_timing": m.food_timing,
                "instructions": m.special_instructions,
            }
            for m in Medicine.objects.filter(user=request.user).prefetch_related("times")
        ],
        "doses": [
            {
                "medicine": log.medicine.name,
                "date": log.date.isoformat(),
                "scheduled_time": log.scheduled_time.strftime("%H:%M"),
                "status": log.status,
                "taken_at": log.actual_taken_time.isoformat()
                if log.actual_taken_time
                else None,
            }
            for log in MedicineDoseLog.objects.filter(user=request.user).select_related(
                "medicine"
            )[:2000]
        ],
        "emergency_contacts": [
            {
                "name": c.name,
                "relationship": c.get_relationship_display(),
                "phone": c.phone,
                "email": c.email,
                "priority": c.priority,
            }
            for c in EmergencyContact.objects.filter(user=request.user)
        ],
        "health_records": [
            {
                "metric": r.metric,
                "value": str(r.value),
                "secondary": str(r.secondary_value) if r.secondary_value else None,
                "unit": r.unit,
                "measured_at": r.measured_at.isoformat(),
                "notes": r.notes,
            }
            for r in HealthRecord.objects.filter(user=request.user)[:2000]
        ],
    }
    medical = MedicalProfile.objects.filter(user=request.user).first()
    if medical:
        payload["medical_profile"] = {
            "conditions": medical.conditions,
            "allergies": medical.allergies,
            "medical_history": medical.medical_history,
            "doctor_name": medical.doctor_name,
        }

    audit.log(request, "data_export", detail="Downloaded personal data export")
    response = JsonResponse(payload, json_dumps_params={"indent": 2})
    response["Content-Disposition"] = 'attachment; filename="mediguardian-data.json"'
    return response


@login_required
@require_GET
def health_check(request):
    """Lightweight liveness endpoint for uptime monitors."""
    return JsonResponse(
        {
            "status": "ok",
            "brand": constants.BRAND_NAME,
            "authenticated": request.user.is_authenticated,
        }
    )
