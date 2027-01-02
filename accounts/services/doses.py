"""Dose generation and status transitions.

Design rules (from the project brief)
-------------------------------------
* Every scheduled dose gets its own tracking record.
* Generation must be idempotent — running it twice never creates duplicates.
* A dose is never automatically marked as *taken*.  The engine may mark a dose
  *missed* once the grace window has elapsed, because that is a fact about
  time, not a claim about the patient.
* Paused / completed medicines do not generate new doses.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

from accounts import constants
from accounts.models import DOSE_GRACE_HOURS, Medicine, MedicineDoseLog

logger = logging.getLogger(__name__)


def scheduled_times_for(medicine):
    """Reminder times for *medicine*.

    Falls back to ``next_due_time`` (and then to the medicine's dose count
    spread over the day) so records created before ``MedicineTime`` existed
    still produce a schedule.
    """
    times = list(medicine.times.order_by("time").values_list("time", flat=True))
    if times:
        return sorted(set(times))

    if medicine.next_due_time:
        return [medicine.next_due_time]

    # Last resort: stagger ``dose_per_day`` doses from 08:00 every 8 hours.
    count = max(1, min(int(medicine.dose_per_day or 1), 6))
    base = timezone.datetime(2000, 1, 1, 8, 0).time()
    return [
        (timezone.datetime.combine(date(2000, 1, 1), base) + timedelta(hours=8 * index)).time()
        for index in range(count)
    ]


def generate_doses_for_date(medicine, day, *, respect_status=True):
    """Create Pending dose rows for *medicine* on *day*. Returns rows created.

    ``get_or_create`` on the model's unique together guarantees no duplicates
    even when the signal, the management command and the dashboard all run.
    """
    if respect_status and medicine.status != constants.MedicineStatus.ACTIVE:
        return []
    if medicine.status == constants.MedicineStatus.COMPLETED:
        return []
    if not medicine.occurs_on(day):
        return []
    if not medicine.is_reminder_enabled:
        return []

    created = []
    for scheduled_time in scheduled_times_for(medicine):
        log, was_created = MedicineDoseLog.objects.get_or_create(
            user_id=medicine.user_id,
            medicine=medicine,
            scheduled_time=scheduled_time,
            date=day,
            defaults={"status": constants.DoseStatus.PENDING.value},
        )
        if was_created:
            created.append(log)
    return created


def generate_for_user(user, *, days_ahead=1, start=None):
    """Generate dose rows for all of *user*'s active medicines.

    ``days_ahead=1`` (default) generates today and tomorrow so a user is never
    left without a schedule if the daily job is delayed.
    """
    start = start or timezone.localdate()
    medicines = Medicine.objects.filter(
        user=user,
        status=constants.MedicineStatus.ACTIVE,
        is_reminder_enabled=True,
    ).prefetch_related("times")

    total = 0
    for offset in range(days_ahead + 1):
        day = start + timedelta(days=offset)
        for medicine in medicines:
            total += len(generate_doses_for_date(medicine, day))
    return total


def generate_all(*, days_ahead=1, start=None):
    """Generate doses for every active medicine (used by the daily task)."""
    start = start or timezone.localdate()
    medicines = Medicine.objects.filter(
        status=constants.MedicineStatus.ACTIVE,
        is_reminder_enabled=True,
    ).select_related("user").prefetch_related("times")

    created = 0
    for offset in range(days_ahead + 1):
        day = start + timedelta(days=offset)
        for medicine in medicines:
            created += len(generate_doses_for_date(medicine, day))
    return created


def refresh_medicine_doses(medicine, *, days_ahead=1):
    """Re-sync dose rows after the medicine's schedule changed.

    Pending rows that no longer match a schedule time (and are in the future)
    are removed; new times are created.  Taken/Missed/Skipped history is never
    deleted.
    """
    now = timezone.localtime()
    valid_times = set(scheduled_times_for(medicine))
    horizon = now.date() + timedelta(days=days_ahead)

    stale = medicine.dose_logs.filter(
        status=constants.DoseStatus.PENDING.value,
        date__gte=now.date(),
        date__lte=horizon,
    ).exclude(scheduled_time__in=valid_times)
    stale_count = stale.count()
    stale.delete()

    created = 0
    for offset in range(days_ahead + 1):
        created += len(generate_doses_for_date(medicine, now.date() + timedelta(days=offset)))
    return {"removed": stale_count, "created": created}


@transaction.atomic
def mark_dose(log, action, *, actor=None, taken_at=None):
    """Apply a status transition and notify interested care members.

    ``action`` is one of ``taken``, ``missed``, ``skipped``, ``pending``.
    """
    log.refresh_from_db(from_queryset=MedicineDoseLog.objects.select_for_update())
    previous = log.status
    if action == previous:
        return log
    if action == constants.DoseStatus.TAKEN.value:
        log.mark_as_taken(taken_at)
        if taken_at is not None:
            latest = log.medicine.dose_logs.filter(
                status=constants.DoseStatus.TAKEN.value, actual_taken_time__isnull=False
            ).order_by("-actual_taken_time").values_list("actual_taken_time", flat=True).first()
            Medicine.objects.filter(pk=log.medicine_id).update(last_taken_at=latest)
    elif action == constants.DoseStatus.MISSED.value:
        log.mark_as_missed()
    elif action == constants.DoseStatus.SKIPPED.value:
        log.mark_as_skipped()
    elif action == constants.DoseStatus.PENDING.value:
        log.reset_to_pending()
    else:
        raise ValueError(f"Unsupported dose action: {action}")

    from accounts.models import Notification
    old = Notification.objects.filter(care_key__startswith="family:", care_key__endswith=f":{log.pk}")
    alerted = old.exists()
    if log.status != constants.DoseStatus.PENDING:
        old.update(is_read=True, valid_until=timezone.now())
    if not alerted and log.status != previous and log.status in (
        constants.DoseStatus.MISSED.value,
        constants.DoseStatus.SKIPPED.value,
    ):
        _notify_care_circle(log, actor=actor)

    if previous == constants.DoseStatus.TAKEN.value and log.status != previous:
        latest = log.medicine.dose_logs.filter(
            status=constants.DoseStatus.TAKEN.value, actual_taken_time__isnull=False
        ).order_by("-actual_taken_time").values_list("actual_taken_time", flat=True).first()
        Medicine.objects.filter(pk=log.medicine_id).update(last_taken_at=latest)
    _refresh_next_due(log.medicine)
    return log


def _notify_care_circle(log, *, actor=None):
    """Tell family/caregivers who opted into missed-dose alerts."""
    from accounts.models import Notification
    from accounts.permissions import people_who_can_view

    from . import audit

    if log.medicine.name.upper().startswith("DUMMY TEST"):
        return
    try:
        recipients = people_who_can_view(
            log.user, constants.Permission.RECEIVE_ALERTS.value
        )
        label = "missed" if log.status == constants.DoseStatus.MISSED.value else "skipped"
        for recipient in recipients:
            Notification.objects.create(
                user=recipient,
                notification_type=constants.NotificationType.DOSE_MISSED.value,
                title=f"{log.user.get_full_name() or log.user.username} {label} a dose",
                message=(
                    f"A dose scheduled at "
                    f"{log.scheduled_time.strftime('%I:%M %p').lstrip('0')} on "
                    f"{log.date:%d %b %Y} was {label}."
                ),
                url="/dashboard/",
            )
        if recipients:
            audit.log(
                None,
                "dose_taken" if log.status == constants.DoseStatus.TAKEN.value else "suspicious",
                user=actor or log.user,
                target=f"dose:{log.pk}",
                detail=f"Notified {len(recipients)} care member(s) about a {label} dose",
            )
    except Exception:  # pragma: no cover - notifications must never block
        logger.exception("Failed to notify care circle for dose %s", log.pk)


def _refresh_next_due(medicine):
    """Keep the legacy ``next_due_time`` column meaningful."""
    upcoming = (
        medicine.dose_logs.filter(
            status=constants.DoseStatus.PENDING.value,
            date__gte=timezone.localdate(),
        )
        .order_by("date", "scheduled_time")
        .first()
    )
    new_value = upcoming.scheduled_time if upcoming else None
    if medicine.next_due_time != new_value:
        Medicine.objects.filter(pk=medicine.pk).update(next_due_time=new_value)


def mark_overdue_doses(user=None):
    """Mark pending doses past their grace window as missed.

    Returns the number of rows updated.  Called by the dashboard (read-only for
    the user, but a factual correction), the reminder page and the Celery task.
    """
    cutoff = timezone.now() - timedelta(hours=DOSE_GRACE_HOURS)
    logs = MedicineDoseLog.objects.filter(
        status=constants.DoseStatus.PENDING.value,
        date__lte=timezone.localdate(),
    ).select_related("medicine")
    if user is not None:
        logs = logs.filter(user=user)

    updated = 0
    for log in logs:
        if log.scheduled_datetime < cutoff and log.medicine.is_active:
            updated += MedicineDoseLog.objects.filter(pk=log.pk, status=constants.DoseStatus.PENDING).update(
                status=constants.DoseStatus.MISSED, marked_at=timezone.now(), updated_at=timezone.now())
    return updated


def todays_doses(user, *, day=None):
    """Ordered today's dose rows for *user* (generating them if missing)."""
    day = day or timezone.localdate()
    generate_for_user(user, days_ahead=0, start=day)
    mark_overdue_doses(user)
    return (
        MedicineDoseLog.objects.filter(user=user, date=day)
        .select_related("medicine")
        .order_by("scheduled_time")
    )


def upcoming_doses(user, *, limit=5, day=None):
    """The next pending doses from now."""
    day = day or timezone.localdate()
    now = timezone.now()
    logs = (
        MedicineDoseLog.objects.filter(
            user=user,
            status=constants.DoseStatus.PENDING.value,
            date__gte=day,
        )
        .select_related("medicine")
        .order_by("date", "scheduled_time")
    )
    upcoming = []
    for log in logs:
        if log.scheduled_datetime >= now:
            upcoming.append(log)
        if len(upcoming) >= limit:
            break
    return upcoming
