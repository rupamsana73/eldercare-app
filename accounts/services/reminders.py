"""Reminder engine.

Runs either from Celery beat (production) or from the ``run_reminders``
management command (cron / manual).  Every function is idempotent: running it
twice in the same window will not create duplicate notifications.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.utils import timezone

from accounts import constants
from accounts.models import MedicineDoseLog

from . import doses, notifications

logger = logging.getLogger(__name__)

DUE_WINDOW_MINUTES = 15


def send_due_reminders(*, window_minutes=DUE_WINDOW_MINUTES):
    """Notify users about doses scheduled in the next ``window_minutes``."""
    now = timezone.now()
    horizon = now + timedelta(minutes=window_minutes)

    candidates = MedicineDoseLog.objects.filter(
        status=constants.DoseStatus.PENDING.value,
        date=now.date(),
    ).select_related("medicine", "user")

    sent = 0
    for log in candidates:
        scheduled = log.scheduled_datetime
        if not (now <= scheduled <= horizon):
            continue
        if not log.medicine.is_reminder_enabled or not log.medicine.is_active:
            continue
        # One reminder per dose: a notification row of that type + url marker.
        already = notifications.Notification.objects.filter(
            user=log.user,
            notification_type=constants.NotificationType.MEDICINE_DUE.value,
            message__startswith=f"{log.medicine.name} is due at",
            created_at__date=now.date(),
        ).exists()
        if already:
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
