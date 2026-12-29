"""Reminder engine.

Runs either from Celery beat (production) or from the ``run_reminders``
management command (cron / manual).  Every function is idempotent: running it
twice in the same window will not create duplicate notifications.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.utils import timezone
from django.db import transaction
from django.urls import reverse

from accounts import constants
from accounts.models import MedicineDoseLog

from . import doses, notifications

logger = logging.getLogger(__name__)

DUE_WINDOW_MINUTES = 15


def send_due_reminders(*, window_minutes=DUE_WINDOW_MINUTES, user=None):
    """One owner alert per dose, including a short catch-up after the due time."""
    now = timezone.now()
    horizon = now + timedelta(minutes=window_minutes)
    start = now - timedelta(minutes=15)
    candidates = MedicineDoseLog.objects.filter(
        status=constants.DoseStatus.PENDING.value,
        date__range=(timezone.localdate(start), timezone.localdate(horizon)),
        medicine__is_reminder_enabled=True,
        medicine__status=constants.MedicineStatus.ACTIVE.value,
    )
    if user is not None:
        candidates = candidates.filter(user=user)
    sent = 0
    for candidate in candidates:
        if not start <= candidate.scheduled_datetime <= horizon:
            continue
        # Serialize concurrent tabs and scheduled workers on this specific dose.
        with transaction.atomic():
            log = candidates.select_for_update().select_related("medicine", "user").filter(pk=candidate.pk).first()
            if not log or not log.medicine.occurs_on(log.date):
                continue
            marker = reverse("dashboard") + f"#dose-{log.pk}"
            if notifications.Notification.objects.filter(
                user_id=log.user_id, url=marker,
                notification_type=constants.NotificationType.MEDICINE_DUE.value,
            ).exists():
                continue
            notifications.medicine_due_reminder(log)
            sent += 1
    return sent


def mark_missed(*, user=None):
    """Flag pending doses whose grace window elapsed."""
    return doses.mark_overdue_doses(user)


def send_daily_summaries():
    """Email/in-app summary for users who had at least one dose today."""
    from django.contrib.auth.models import User

    from .dashboard import today_summary

    sent = 0
    users = User.objects.filter(
        dose_logs__date=timezone.localdate(), is_active=True
    ).distinct()
    for user in users:
        summary = today_summary(user)
        if not summary["total"]:
            continue
        exist = notifications.Notification.objects.filter(
            user=user,
            notification_type=constants.NotificationType.DAILY_SUMMARY.value,
            created_at__date=timezone.localdate(),
        ).exists()
        if exist:
            continue
        notifications.daily_summary(user, summary)
        sent += 1
    return sent


def run_all():
    """Entry point used by Celery beat and the management command."""
    generated = doses.generate_all(days_ahead=1)
    missed = mark_missed()
    due = send_due_reminders()
    summaries = send_daily_summaries()
    result = {
        "doses_generated": generated,
        "doses_missed": missed,
        "reminders_sent": due,
        "summaries_sent": summaries,
    }
    logger.info("Reminder engine run: %s", result)
    return result
