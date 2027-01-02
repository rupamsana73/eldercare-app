"""Medicine CRUD, schedules and per-dose tracking."""

from __future__ import annotations

import logging
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from accounts import constants, family
from accounts.forms import MedicineForm
from accounts.models import Medicine, MedicineDoseLog
from accounts.permissions import can_view, resolve_owner
from accounts.services import audit, dashboard as dashboard_service, doses, medicines

logger = logging.getLogger(__name__)


def _owned_medicine(request, med_id):
    """Fetch a medicine the current user may *manage* (owner only)."""
    medicine = get_object_or_404(Medicine, pk=med_id)
    if medicine.user_id != request.user.pk and not request.user.is_superuser:
        raise PermissionDenied("You can only change your own medicines.")
    return medicine


def _target(request):
    raw = request.POST.get("owner") if request.method=="POST" else request.GET.get("owner")
    if raw is None:
        return request.user
    if not raw.isdecimal() or len(raw)>10:
        raise PermissionDenied
    from django.contrib.auth import get_user_model
    owner = get_object_or_404(get_user_model(), pk=int(raw), is_active=True)
    family.authorize(request.user, owner, lock=request.method=="POST")
    return owner


@login_required
@require_GET
def add_medicine(request):
    owner = _target(request)
    form = MedicineForm(user=owner, actor=request.user)
    return render(
        request,
        "medicines/add_medicine.html",
        {"form": form, "page_title": "Add medicine"},
    )


@login_required
@require_POST
@transaction.atomic
def add_medicine_submit(request):
    owner = _target(request)
    form = MedicineForm(request.POST, request.FILES, user=owner, actor=request.user)
    if not form.is_valid():
        return render(
            request,
            "medicines/add_medicine.html",
            {"form": form, "page_title": "Add medicine"},
            status=400,
        )
    medicines.save_medicine(form, user=owner, actor=request.user)
    messages.success(request, "Medicine added. Schedule saved.")
    return redirect(family.destination(request.user, owner))


@login_required
@require_GET
def manage_medicine(request):
    owner = resolve_owner(request)
    if not can_view(request.user, owner, constants.Permission.VIEW_MEDICINES.value):
        return redirect("dashboard")

    querystring = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "")
    medicines_qs = (
        Medicine.objects.filter(user=owner)
        .select_related("stock").prefetch_related("times")
        .annotate(
            taken_count=Count(
                "dose_logs",
                filter=Q(
                    dose_logs__status=constants.DoseStatus.TAKEN.value,
                    dose_logs__date__gte=timezone.localdate() - timedelta(days=30),
                ),
            )
        )
    )
    if querystring:
        medicines_qs = medicines_qs.filter(name__icontains=querystring)
    if status_filter in dict(constants.MedicineStatus.choices):
        medicines_qs = medicines_qs.filter(status=status_filter)

    return render(
        request,
        "medicines/manage_medicine.html",
        {
            "medicines": medicines_qs,
            "owner": owner,
            "is_viewing_shared": owner.pk != request.user.pk,
            "can_manage": owner.pk == request.user.pk,
            "can_edit": family.editor(request.user, owner),
            "photo_ids": family.photo_ids(request.user, owner),
            "history": can_view(request.user, owner, "view_adherence"),
            "query": querystring,
            "status_filter": status_filter,
            "status_choices": constants.MedicineStatus.choices,
            "page_title": "My medicines",
        },
    )


@login_required
@require_GET
def medicine_detail(request, med_id):
    medicine = get_object_or_404(Medicine, pk=med_id)
    if not can_view(
        request.user, medicine.user, constants.Permission.VIEW_MEDICINES.value
    ):
        raise PermissionDenied("You do not have access to this medicine.")
    if not can_view(request.user, medicine.user, "view_adherence"):
        raise PermissionDenied
    logs = medicine.dose_logs.select_related("medicine").order_by("-date", "scheduled_time")[:60]
    adherence = dashboard_service.overall_adherence(medicine.user)
    return render(
        request,
        "medicines/medicine_detail.html",
        {
            "medicine": medicine,
            "logs": logs,
            "adherence": adherence,
            "can_manage": medicine.user_id == request.user.pk,
            "page_title": medicine.name,
        },
    )


@login_required
@require_GET
def edit_medicine(request, med_id):
    medicine = get_object_or_404(Medicine, pk=med_id)
    family.authorize(request.user, medicine.user)
    form = MedicineForm(instance=medicine, user=medicine.user, actor=request.user)
    return render(
        request,
        "medicines/edit_medicine.html",
        {"form": form, "medicine": medicine, "page_title": f"Edit {medicine.name}"},
    )


@login_required
@require_POST
@transaction.atomic
def edit_medicine_submit(request, med_id):
    medicine = get_object_or_404(Medicine.objects.select_for_update(), pk=med_id)
    family.authorize(request.user, medicine.user, lock=True)
    form = MedicineForm(request.POST, request.FILES, instance=medicine, user=medicine.user, actor=request.user)
    if not form.is_valid():
        return render(
            request,
            "medicines/edit_medicine.html",
            {
                "form": form,
                "medicine": medicine,
                "page_title": f"Edit {medicine.name}",
            },
            status=400,
        )
    medicines.save_medicine(form, user=medicine.user, actor=request.user)
    messages.success(request, "Medicine updated and today's schedule refreshed.")
    return redirect(family.destination(request.user, medicine.user))


@login_required
@require_POST
def pause_medicine(request, med_id):
    medicine = _owned_medicine(request, med_id)
    medicines.set_status(
        medicine, constants.MedicineStatus.PAUSED.value, actor=request.user, request=request
    )
    messages.success(request, f"{medicine.name} is paused. No new reminders will be sent.")
    return redirect("manage_medicine")


@login_required
@require_POST
def resume_medicine(request, med_id):
    medicine = _owned_medicine(request, med_id)
    medicines.set_status(
        medicine, constants.MedicineStatus.ACTIVE.value, actor=request.user, request=request
    )
    messages.success(request, f"{medicine.name} is active again.")
    return redirect("manage_medicine")


@login_required
@require_POST
def complete_medicine(request, med_id):
    medicine = _owned_medicine(request, med_id)
    medicines.set_status(
        medicine, constants.MedicineStatus.COMPLETED.value, actor=request.user, request=request
    )
    messages.success(request, f"{medicine.name} was marked as completed.")
    return redirect("manage_medicine")


@login_required
@require_POST
def delete_medicine(request, med_id):
    medicine = _owned_medicine(request, med_id)
    name = medicine.name
    medicines.delete_medicine(medicine, actor=request.user, request=request)
    messages.success(request, f"{name} was deleted.")
    return redirect("manage_medicine")


@login_required
@require_POST
def toggle_medicine_status(request):
    """AJAX status switch used by the reminder page."""
    med_id = request.POST.get("medicine_id") or request.POST.get("med_id")
    medicine = get_object_or_404(Medicine, pk=med_id, user=request.user)
    new_status = request.POST.get("status")
    if new_status not in dict(constants.MedicineStatus.choices):
        new_status = (
            constants.MedicineStatus.PAUSED.value
            if medicine.status == constants.MedicineStatus.ACTIVE.value
            else constants.MedicineStatus.ACTIVE.value
        )
    medicines.set_status(medicine, new_status, actor=request.user, request=request)
    return JsonResponse({"success": True, "status": medicine.status})


@login_required
@require_POST
def toggle_reminder_setting(request):
    med_id = request.POST.get("medicine_id")
    enabled = request.POST.get("is_enabled") in ("true", "True", "1", "on")
    medicine = get_object_or_404(Medicine, pk=med_id, user=request.user)
    medicine.is_reminder_enabled = enabled
    medicine.save(update_fields=["is_reminder_enabled", "updated_at"])
    if enabled:
        doses.refresh_medicine_doses(medicine)
    else:
        medicine.dose_logs.filter(
            status=constants.DoseStatus.PENDING.value,
            date__gte=timezone.localdate(),
        ).delete()
    if request.POST.get("return_to") == "reminders":
        messages.success(request, f"Reminders turned {'on' if enabled else 'off'} for {medicine.name}.")
        return redirect("reminder")
    return JsonResponse({"success": True, "is_enabled": enabled})


@login_required
@require_POST
@transaction.atomic
def mark_dose(request, log_id):
    """Mark a single dose as Taken / Missed / Skipped / Pending."""
    log = get_object_or_404(
        MedicineDoseLog.objects.select_for_update().select_related("medicine", "user"), pk=log_id
    )
    is_owner = log.user_id == request.user.pk
    is_caregiver = can_view(
        request.user, log.user, constants.Permission.VIEW_ADHERENCE.value
    ) and hasattr(request.user, "care_links_as_member")
    if not (is_owner or request.user.is_superuser or is_caregiver):
        raise PermissionDenied("You cannot change this dose.")
    if not is_owner and not request.user.is_superuser:
        # Caregivers may only *view* adherence; changing it is the owner's job.
        raise PermissionDenied("Only {0} can mark this dose.".format(log.user.username))

    action = (request.POST.get("action") or "").capitalize()
    allowed = dict(constants.DoseStatus.choices)
    if action not in allowed:
        return JsonResponse(
            {"success": False, "error": "Unknown action."}, status=400
        )

    doses.mark_dose(log, action, actor=request.user)
    if action == constants.DoseStatus.TAKEN.value:
        audit.log(
            request,
            "dose_taken",
            target=f"dose:{log.pk}",
            detail=f"{log.medicine.name} {log.date} {log.scheduled_time}",
        )
    elif action == constants.DoseStatus.SKIPPED.value:
        audit.log(request, "dose_skipped", target=f"dose:{log.pk}")

    summary = dashboard_service.today_summary(log.user)
    if request.headers.get("x-requested-with") == "XMLHttpRequest" or request.content_type == "application/json":
        return JsonResponse(
            {
                "success": True,
                "status": log.status,
                "adherence": summary["adherence"],
                "taken": summary["taken"],
                "total": summary["total"],
            }
        )
    messages.success(request, f"{log.medicine.name} marked as {log.status.lower()}.")
    return redirect(request.POST.get("next") or "dashboard")


@login_required
@require_GET
def reminder_view(request):
    """Reminder centre: upcoming, taken, missed and skipped doses today."""
    owner = resolve_owner(request)
    if not can_view(request.user, owner, constants.Permission.VIEW_MEDICINES.value):
        return redirect("dashboard")

    doses.generate_for_user(owner, days_ahead=0)
    doses.mark_overdue_doses(owner)
    today = timezone.localdate()
    logs = list(
        MedicineDoseLog.objects.filter(user=owner, date=today)
        .select_related("medicine")
        .order_by("scheduled_time")
    )
    now = timezone.localtime()
    upcoming, taken, missed, skipped = [], [], [], []
    for log in logs:
        if log.status == constants.DoseStatus.TAKEN.value:
            taken.append(log)
        elif log.status == constants.DoseStatus.MISSED.value:
            missed.append(log)
        elif log.status == constants.DoseStatus.SKIPPED.value:
            skipped.append(log)
        else:
            log.is_alert = (
                log.scheduled_datetime >= now
                and (log.scheduled_datetime - now).total_seconds() <= 30 * 60
            )
            upcoming.append(log)

    medicines_qs = Medicine.objects.filter(user=owner).prefetch_related("times")
    return render(
        request,
        "medicines/reminder.html",
        {
            "owner": owner,
            "is_viewing_shared": owner.pk != request.user.pk,
            "can_manage": owner.pk == request.user.pk,
            "timeline": logs,
            "show_status": owner.pk == request.user.pk or can_view(
                request.user, owner, constants.Permission.VIEW_ADHERENCE.value
            ),
            "upcoming_meds": upcoming,
            "completed_meds": taken,
            "missed_meds": missed,
            "skipped_meds": skipped,
            "medicines": medicines_qs,
            "show_evening_warning": now.hour >= 21 and bool(missed),
            "summary": dashboard_service.today_summary(owner),
            "page_title": "Reminders",
        },
    )


@login_required
@require_GET
def adherence_api(request):
    """JSON feed used by the dashboard charts (no fake data)."""
    owner = resolve_owner(request)
    if not can_view(request.user, owner, constants.Permission.VIEW_ADHERENCE.value):
        return JsonResponse({"success": False, "error": "Not permitted"}, status=403)
    return JsonResponse(
        {
            "success": True,
            "today": dashboard_service.today_summary(owner),
            "weekly": [
                {
                    "label": point["label"],
                    "adherence": point["adherence"],
                    "taken": point["taken"],
                    "total": point["total"],
                }
                for point in dashboard_service.weekly_adherence(owner)
            ],
            "monthly": [
                {
                    "label": point["label"],
                    "taken": point["taken"],
                    "missed": point["missed"],
                }
                for point in dashboard_service.monthly_activity(owner)
            ],
        }
    )


@login_required
@require_GET
def nearby_pharmacy_view(request):
    return render(request, "prescription/nearby_pharmacy.html", {"page_title": "Nearby pharmacies"})
