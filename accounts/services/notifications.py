"""Notification creation and delivery helpers.

In-app notifications are always created (cheap, reliable).  Email delivery is
attempted when an email backend is configured and never raises into the caller.
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.urls import reverse

from accounts import constants
from accounts.models import Notification

logger = logging.getLogger(__name__)


def notify(
    user,
    *,
    title,
    message="",
    url="",
    notification_type=constants.NotificationType.SYSTEM.value,
    email=False,
):
    """Create an in-app notification, optionally sending an email copy."""
    notification = Notification.objects.create(
        user=user,
        title=title[:150],
        message=message,
        url=url,
        notification_type=notification_type,
        channels=[constants.NotificationChannel.IN_APP.value],
    )
    if email and getattr(user, "email", ""):
        sent = send_email(user, title, message, url)
        if sent:
            Notification.objects.filter(pk=notification.pk).update(
                delivered_by_email=True,
                channels=[
                    constants.NotificationChannel.IN_APP.value,
                    constants.NotificationChannel.EMAIL.value,
                ],
            )
    return notification


def send_email(user, title, message, url=""):
    """Send a plain-text email. Returns True on success."""
    body = message
    if url:
        base = getattr(settings, "SITE_PROTOCOL", "https") + "://" + getattr(
            settings, "SITE_DOMAIN", "localhost"
        )
        body = f"{message}\n\n{base}{url}"
    try:
        send_mail(
            subject=f"Mediguardian — {title}",
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )
        return True
    except Exception:  # pragma: no cover - depends on external SMTP
        logger.exception("Could not email notification to %s", user.email)
        return False


def unread_count(user):
    if not getattr(user, "is_authenticated", False):
        return 0
    return Notification.objects.filter(user=user, is_read=False).count()


def mark_all_read(user):
    from django.utils import timezone

    return Notification.objects.filter(user=user, is_read=False).update(
        is_read=True, read_at=timezone.now()
    )


def medicine_due_reminder(log):
    """Notify the owner (and care members with alerts) that a dose is due."""
    from accounts.permissions import people_who_can_view

    when = log.scheduled_time.strftime("%I:%M %p").lstrip("0")
    notify(
        log.user,
        title="Medicine reminder",
        message=f"{log.medicine.name} is due at {when}.",
        url=reverse("dashboard") + f"#dose-{log.pk}",
        notification_type=constants.NotificationType.MEDICINE_DUE.value,
    )
    # Explicit non-clinical tests must never alert other people.
    if log.medicine.name.startswith("DUMMY TEST - DO NOT TAKE"):
        return
    for member in people_who_can_view(
        log.user, constants.Permission.RECEIVE_ALERTS.value
    ):
        notify(
            member,
            title=f"Medicine due for {log.user.get_full_name() or log.user.username}",
            message=f"{log.medicine.name} is due at {when}.",
            url=reverse("dashboard"),
            notification_type=constants.NotificationType.MEDICINE_DUE.value,
        )


def daily_summary(user, summary):
    """Send a daily adherence summary."""
    body = (
        f"Today you had {summary['total']} scheduled dose(s): "
        f"{summary['taken']} taken, {summary['missed']} missed, "
        f"{summary['skipped']} skipped and {summary['pending']} still pending. "
        f"Adherence: {summary['adherence']}%."
    )
    return notify(
        user,
        title="Your daily medicine summary",
        message=body,
        url=reverse("dashboard"),
        notification_type=constants.NotificationType.DAILY_SUMMARY.value,
        email=True,
    )
