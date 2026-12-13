"""Background tasks.

Celery is optional: when it is not installed (local development, simple
deployments) the decorated functions still run synchronously, and the
``run_reminders`` management command covers scheduled execution via cron.
"""

from __future__ import annotations

import logging

from django.utils import timezone

from .services import doses, reminders

logger = logging.getLogger(__name__)

try:  # pragma: no cover - celery is an optional dependency
    from celery import shared_task
except Exception:  # pragma: no cover

    def shared_task(func=None, **_kwargs):
        def wrapper(inner):
            inner.delay = inner  # allow .delay() calls to work synchronously
            return inner

        return wrapper(func) if func else wrapper


@shared_task
def generate_daily_doses():
    created = doses.generate_all(days_ahead=1)
    logger.info("generate_daily_doses created %s rows", created)
    return created


@shared_task
def mark_missed_doses():
    updated = doses.mark_overdue_doses()
    logger.info("mark_missed_doses updated %s rows", updated)
    return updated


@shared_task
def send_due_reminders():
    return reminders.send_due_reminders()


@shared_task
def send_daily_summaries_task():
    from .services import notifications
    from django.contrib.auth.models import User
    from .services.dashboard import today_summary

    sent = 0
    for user in User.objects.filter(
        dose_logs__date=timezone.localdate(), is_active=True
    ).distinct():
        summary = today_summary(user)
        if not summary["total"]:
            continue
        exists = notifications.Notification.objects.filter(
            user=user,
            notification_type="daily_summary",
            created_at__date=timezone.localdate(),
        ).exists()
        if exists:
            continue
        notifications.daily_summary(user, summary)
        sent += 1
    return sent
