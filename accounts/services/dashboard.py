"""Dashboard statistics — every number is derived from database rows.

No sample data, no random values: if a user has no doses the dashboard shows
zeros and an empty state.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, Q
from django.utils import timezone

from accounts import constants
from accounts.models import (
    EmergencyContact,
    HealthRecord,
    Medicine,
    MedicineDoseLog,
)

from . import doses


def adherence_percent(taken, total):
    if not total:
        return 0
    return int(round(Decimal(taken) / Decimal(total) * 100))


def today_summary(user):
    """Counts for today's doses (taken / pending / missed / skipped)."""
    day = timezone.localdate()
    logs = MedicineDoseLog.objects.filter(user=user, date=day)
    counts = logs.aggregate(
        total=Count("id"),
        taken=Count("id", filter=Q(status=constants.DoseStatus.TAKEN.value)),
        pending=Count("id", filter=Q(status=constants.DoseStatus.PENDING.value)),
        missed=Count("id", filter=Q(status=constants.DoseStatus.MISSED.value)),
        skipped=Count("id", filter=Q(status=constants.DoseStatus.SKIPPED.value)),
    )
    counts["adherence"] = adherence_percent(counts["taken"], counts["total"])
    counts["remaining"] = counts["pending"]
    return counts


def weekly_adherence(user, *, weeks=1):
    """Adherence per day for the last ``7 * weeks`` days (oldest first)."""
    today = timezone.localdate()
    start = today - timedelta(days=7 * weeks - 1)
    rows = (
        MedicineDoseLog.objects.filter(user=user, date__gte=start, date__lte=today)
        .values("date")
        .annotate(
            total=Count("id"),
            taken=Count("id", filter=Q(status=constants.DoseStatus.TAKEN.value)),
            missed=Count("id", filter=Q(status=constants.DoseStatus.MISSED.value)),
        )
        .order_by("date")
    )
    by_date = {row["date"]: row for row in rows}
    series = []
    for offset in range((today - start).days + 1):
        day = start + timedelta(days=offset)
        row = by_date.get(day, {"total": 0, "taken": 0, "missed": 0})
        series.append(
            {
                "date": day,
                "label": day.strftime("%a %d"),
                "total": row["total"],
                "taken": row["taken"],
                "missed": row["missed"],
                "adherence": adherence_percent(row["taken"], row["total"]),
            }
        )
    return series


def monthly_activity(user, *, days=30):
    """Daily taken vs missed counts for the activity chart."""
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    rows = (
        MedicineDoseLog.objects.filter(user=user, date__gte=start, date__lte=today)
        .values("date")
        .annotate(
            taken=Count("id", filter=Q(status=constants.DoseStatus.TAKEN.value)),
            missed=Count("id", filter=Q(status=constants.DoseStatus.MISSED.value)),
            total=Count("id"),
        )
        .order_by("date")
    )
    by_date = {row["date"]: row for row in rows}
    series = []
    for offset in range((today - start).days + 1):
        day = start + timedelta(days=offset)
        row = by_date.get(day, {"taken": 0, "missed": 0, "total": 0})
        series.append(
            {
                "date": day,
                "label": day.strftime("%d %b"),
                "taken": row["taken"],
                "missed": row["missed"],
                "total": row["total"],
            }
        )
    return series


def overall_adherence(user, *, days=30):
    start = timezone.localdate() - timedelta(days=days - 1)
    row = MedicineDoseLog.objects.filter(user=user, date__gte=start).aggregate(
        total=Count("id"),
        taken=Count("id", filter=Q(status=constants.DoseStatus.TAKEN.value)),
    )
    return {
        "total": row["total"],
        "taken": row["taken"],
        "percent": adherence_percent(row["taken"], row["total"]),
        "window_days": days,
    }


def streak(user):
    """Consecutive days (ending today) where every scheduled dose was taken."""
    from accounts.models import UserProfile

    today = timezone.localdate()
    rows = (
        MedicineDoseLog.objects.filter(user=user, date__gte=today - timedelta(days=180))
        .values("date")
        .annotate(
            total=Count("id"),
            unresolved=Count(
                "id",
                filter=Q(status__in=[
                    constants.DoseStatus.MISSED.value,
                    constants.DoseStatus.SKIPPED.value,
                ]),
            ),
        )
        .order_by("-date")
    )
    by_date = {row["date"]: row for row in rows}

    current = 0
    cursor = today
    while True:
        row = by_date.get(cursor)
        if row is None:
            # No doses scheduled (or not recorded yet): skip neutral days.
            if cursor == today:
                cursor -= timedelta(days=1)
                if cursor < today - timedelta(days=180):
                    break
                continue
            break
        if row["total"] and row["unresolved"] == 0:
            current += 1
            cursor -= timedelta(days=1)
        else:
            break

    profile = UserProfile.objects.filter(user=user).first()
    if profile:
        best = max(profile.best_streak, current)
        if profile.current_streak != current or profile.best_streak != best:
            UserProfile.objects.filter(pk=profile.pk).update(
                current_streak=current, best_streak=best
            )
    return current


def drug_mix(user):
    """Active medicines grouped by drug classification (for the doughnut chart)."""
    rows = (
        Medicine.objects.filter(user=user, status=constants.MedicineStatus.ACTIVE)
        .values("drug_classification")
        .annotate(count=Count("id"))
        .order_by("-count")
    )
    return [
        {"label": row["drug_classification"], "count": row["count"]}
        for row in rows
    ]


def recent_activity(user, *, limit=8):
    """Human readable recent events built from real rows."""
    events = []
    for log in (
        MedicineDoseLog.objects.filter(
            user=user,
            status__in=[
                constants.DoseStatus.TAKEN.value,
                constants.DoseStatus.MISSED.value,
                constants.DoseStatus.SKIPPED.value,
            ],
        )
        .select_related("medicine")
        .order_by("-date", "-updated_at")[:limit]
    ):
        events.append(
            {
                "when": log.updated_at,
                "icon": {
                    constants.DoseStatus.TAKEN.value: "bi-check-circle-fill",
                    constants.DoseStatus.MISSED.value: "bi-exclamation-circle-fill",
                    constants.DoseStatus.SKIPPED.value: "bi-dash-circle-fill",
                }.get(log.status, "bi-circle"),
                "colour": log.status_colour,
                "title": f"{log.medicine.name} — {log.status.lower()}",
                "detail": log.date.strftime("%d %b %Y"),
                "url": "/medicine/manage/",
            }
        )
    for record in HealthRecord.objects.filter(user=user).order_by("-created_at")[:3]:
        events.append(
            {
                "when": record.created_at,
                "icon": "bi-heart-pulse",
                "colour": "info",
                "title": f"{record.get_metric_display()} recorded",
                "detail": f"{record.display_value} {record.unit}".strip(),
                "url": "/health/",
            }
        )
    events.sort(key=lambda item: item["when"] or timezone.now(), reverse=True)
    return events[:limit]


def build_dashboard(user):
    """Everything the dashboard template needs, from one call."""
    today = doses.todays_doses(user, days_ahead=1)
    return {
        "first_pending": next((dose for dose in today if dose.status == constants.DoseStatus.PENDING), None),
        "summary": today_summary(user),
        "today_doses": today,
        "upcoming": doses.upcoming_doses(user, limit=4),
        "weekly": weekly_adherence(user),
        "monthly": monthly_activity(user),
        "overall": overall_adherence(user),
        "streak": streak(user),
        "drug_mix": drug_mix(user),
        "activity": recent_activity(user),
        "medicines": Medicine.objects.filter(user=user)
        .prefetch_related("times")
        .order_by("name"),
        "active_count": Medicine.objects.filter(
            user=user, status=constants.MedicineStatus.ACTIVE
        ).count(),
        "emergency_contacts": EmergencyContact.objects.filter(user=user)[:3],
        "health_records": HealthRecord.objects.filter(user=user)[:3],
    }
