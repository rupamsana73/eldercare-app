"""Health record helpers: chart series and validated metric bounds.

Medigurdian only stores and charts what the user measured.  It never derives a
diagnosis from these numbers; the UI links to a doctor instead.
"""

from __future__ import annotations

from datetime import timedelta

from django.db.models import Avg, Max, Min
from django.utils import timezone

from accounts import constants
from accounts.models import HealthRecord

# Plausible entry ranges, used for validation messages — NOT clinical advice.
METRIC_RANGES = {
    constants.HealthMetric.BLOOD_PRESSURE: {"min": 50, "max": 300, "secondary_min": 20, "secondary_max": 200},
    constants.HealthMetric.BLOOD_GLUCOSE: {"min": 20, "max": 800},
    constants.HealthMetric.WEIGHT: {"min": 10, "max": 400},
    constants.HealthMetric.HEART_RATE: {"min": 25, "max": 250},
    constants.HealthMetric.SPO2: {"min": 50, "max": 100},
    constants.HealthMetric.TEMPERATURE: {"min": 30, "max": 45},
}

METRIC_UNITS = {
    constants.HealthMetric.BLOOD_PRESSURE: "mmHg",
    constants.HealthMetric.BLOOD_GLUCOSE: "mg/dL",
    constants.HealthMetric.WEIGHT: "kg",
    constants.HealthMetric.HEART_RATE: "bpm",
    constants.HealthMetric.SPO2: "%",
    constants.HealthMetric.TEMPERATURE: "°C",
}

METRIC_LABELS = {
    constants.HealthMetric.BLOOD_PRESSURE: ("Systolic", "Diastolic"),
    constants.HealthMetric.BLOOD_GLUCOSE: ("Blood glucose", None),
    constants.HealthMetric.WEIGHT: ("Weight", None),
    constants.HealthMetric.HEART_RATE: ("Heart rate", None),
    constants.HealthMetric.SPO2: ("Oxygen saturation", None),
    constants.HealthMetric.TEMPERATURE: ("Body temperature", None),
}


def series_for(user, metric, *, days=90, limit=None):
    """Chronological chart series for one metric."""
    start = timezone.now() - timedelta(days=days)

    records = HealthRecord.objects.filter(
        user=user, metric=metric, measured_at__gte=start
    ).order_by("measured_at")
    if limit:
        records = records[:limit]

    labels, values, secondary = [], [], []
    for record in records:
        labels.append(record.measured_at.strftime("%d %b"))
        values.append(float(record.value))
        if record.secondary_value is not None:
            secondary.append(float(record.secondary_value))
    return {
        **chart_payload(labels, values, secondary, metric),
        "labels": labels,
        "values": values,
        "secondary": secondary,
    }


def chart_payload(labels, values, secondary, metric):
    return {
        "labels": labels,
        "values": values,
        "secondary": secondary,
        "metric": metric,
        "metric_label": METRIC_LABELS.get(metric, (metric, None))[0],
        "unit": METRIC_UNITS.get(metric, ""),
        "primary_name": METRIC_LABELS.get(metric, ("Value", None))[0],
        "secondary_name": METRIC_LABELS.get(metric, ("", None))[1],
    }


def latest(user, metric):
    return HealthRecord.objects.filter(user=user, metric=metric).order_by("-measured_at").first()


def stats(user, metric, *, days=30):
    start = timezone.now() - timedelta(days=days)
    row = HealthRecord.objects.filter(
        user=user, metric=metric, measured_at__gte=start
    ).aggregate(avg=Avg("value"), low=Min("value"), high=Max("value"), count_=Avg("value"))
    count = HealthRecord.objects.filter(
        user=user, metric=metric, measured_at__gte=start
    ).count()
    return {
        "average": round(row["avg"], 1) if row["avg"] is not None else None,
        "min": row["low"],
        "max": row["high"],
        "count": count,
        "unit": METRIC_UNITS.get(metric, ""),
    }


def metric_cards(user):
    rows = HealthRecord.objects.filter(user=user).order_by("metric", "-measured_at")
    seen = {}
    for record in rows:
        if record.metric not in seen:
            seen[record.metric] = record
    return [
        {"metric": metric, "record": seen.get(metric), "label": label}
        for metric, (label, _) in METRIC_LABELS.items()
    ]
