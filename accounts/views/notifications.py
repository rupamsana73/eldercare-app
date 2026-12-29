"""Notification centre and JSON polling endpoint."""

from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from django.views.decorators.cache import never_cache
from django.utils import timezone
from accounts.services import doses, reminders

from django.db import transaction
from django.urls import reverse
from accounts import constants
from accounts.services import audit
from accounts.models import Notification, MedicineDoseLog
from accounts.services import notifications as notification_service


@login_required
@require_GET
def notification_list(request):
    items = Notification.objects.filter(user=request.user)[:100]
    return render(
        request,
        "notifications/list.html",
        {
            "notifications": items,
            "unread": notification_service.unread_count(request.user),
            "page_title": "Notifications",
        },
    )


@login_required
@require_POST
def mark_read(request, notification_id):
    notification = get_object_or_404(Notification, pk=notification_id, user=request.user)
    notification.mark_read()
    return redirect(notification.url or "notification_list")


@login_required
@require_POST
def mark_all_read(request):
    notification_service.mark_all_read(request.user)
    return redirect("notification_list")


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def notification_feed(request):
    """JSON feed for the header badge (polled every 60s by static/app.js)."""
    created = 0
    if request.method == "POST":
        today = timezone.localdate().isoformat()
        if request.session.get("reminders_generated") != today:
            doses.generate_for_user(request.user, days_ahead=1)
            request.session["reminders_generated"] = today
        created = reminders.send_due_reminders(user=request.user)
    items = list(Notification.objects.filter(user=request.user, is_read=False)[:10])
    actions = {}
    for dose in pending_today(request.user):
        if dose.medicine.occurs_on(dose.date):
            actions[reverse("dashboard") + f"#dose-{dose.pk}"] = {
                "name": dose.medicine.name, "amount": dose.medicine.dosage_display,
                "time": dose.scheduled_time.strftime("%H:%M"),
                "version": dose.updated_at.isoformat(),
            }
    return JsonResponse(
        {
            "unread": notification_service.unread_count(request.user),
            "created": created,
            "items": [
                {
                    "id": item.pk,
                    "dose": actions.get(item.url) if item.notification_type == constants.NotificationType.MEDICINE_DUE.value else None,
                    "title": item.title,
                    "message": item.message,
                    "url": item.url,
                    "created": timezone.localtime(item.created_at).strftime("%d %b, %H:%M"),
                }
                for item in items
            ],
        }
    )


def pending_today(user):
    return MedicineDoseLog.objects.select_related("medicine").filter(
        user=user, medicine__user=user, date=timezone.localdate(),
        medicine__status=constants.MedicineStatus.ACTIVE.value,
        medicine__is_reminder_enabled=True, status=constants.DoseStatus.PENDING.value,
    )


@login_required
@require_POST
@transaction.atomic
def notification_taken(request, notification_id):
    item = get_object_or_404(Notification.objects.select_for_update(), pk=notification_id,
                             user=request.user, notification_type=constants.NotificationType.MEDICINE_DUE.value)
    prefix = reverse("dashboard") + "#dose-"
    key = item.url.removeprefix(prefix)
    if item.is_read or not item.url.startswith(prefix) or not key.isdecimal():
        return HttpResponse(status=409)
    dose = pending_today(request.user).select_for_update().filter(pk=key).first()
    if (not dose or not dose.medicine.occurs_on(dose.date)
            or request.POST.get("version") != dose.updated_at.isoformat()):
        return HttpResponse(status=409)
    doses.mark_dose(dose, constants.DoseStatus.TAKEN.value, actor=request.user)
    item.mark_read()
    audit.log(request, "dose_taken", target=f"dose:{dose.pk}")
    return JsonResponse({"success": True})
