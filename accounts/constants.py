"""Shared constants for Mediguardian.

Centralising choices and permission keys avoids drift between models, forms,
templates and tests.
"""

from django.db import models


# ---------------------------------------------------------------------------
# Branding
# ---------------------------------------------------------------------------
BRAND_NAME = "Mediguardian"
BRAND_TAGLINE = "Your Health, Our Responsibility."


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------
class Role(models.TextChoices):
    ELDERLY = "elderly", "Elderly user"
    FAMILY = "family", "Family member"
    CAREGIVER = "caregiver", "Caregiver"
    ADMIN = "admin", "Administrator"


STAFF_ROLES = {Role.ADMIN}


# ---------------------------------------------------------------------------
# Care link permissions (stored as a list of keys on CareLink.permissions)
# ---------------------------------------------------------------------------
class Permission(models.TextChoices):
    VIEW_MEDICINES = "view_medicines", "View medicine schedules"
    VIEW_ADHERENCE = "view_adherence", "View adherence reports"
    VIEW_HEALTH = "view_health", "View health records"
    VIEW_EMERGENCY = "view_emergency", "View emergency contacts"
    RECEIVE_ALERTS = "receive_alerts", "Receive missed-dose alerts"


DEFAULT_SHARED_PERMISSIONS = [
    Permission.VIEW_MEDICINES.value,
    Permission.VIEW_ADHERENCE.value,
]

READ_ONLY_PERMISSIONS = {
    Permission.VIEW_MEDICINES.value,
    Permission.VIEW_ADHERENCE.value,
    Permission.VIEW_HEALTH.value,
    Permission.VIEW_EMERGENCY.value,
    Permission.RECEIVE_ALERTS.value,
}

PERMISSION_LABELS = {choice.value: choice.label for choice in Permission}
# Editing can only be granted after the invitation has been accepted.
PERMISSION_LABELS["manage_medicines"] = "Add and edit medicines, notes and photos"


# ---------------------------------------------------------------------------
# Medication
# ---------------------------------------------------------------------------
class DoseStatus(models.TextChoices):
    PENDING = "Pending", "Pending"
    TAKEN = "Taken", "Taken"
    MISSED = "Missed", "Missed"
    SKIPPED = "Skipped", "Skipped"


class MedicineStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    PAUSED = "paused", "Paused"
    COMPLETED = "completed", "Completed"


WEEKDAYS = [
    ("Mon", "Monday"),
    ("Tue", "Tuesday"),
    ("Wed", "Wednesday"),
    ("Thu", "Thursday"),
    ("Fri", "Friday"),
    ("Sat", "Saturday"),
    ("Sun", "Sunday"),
]

UNIT_CHOICES = [
    ("mg", "mg"),
    ("ml", "ml"),
    ("tablet", "tablet"),
    ("capsule", "capsule"),
    ("drop", "drop"),
    ("puff", "puff"),
    ("sachet", "sachet"),
    ("unit", "unit"),
]


# ---------------------------------------------------------------------------
# Health records
# ---------------------------------------------------------------------------
class HealthMetric(models.TextChoices):
    BLOOD_PRESSURE = "blood_pressure", "Blood pressure"
    BLOOD_GLUCOSE = "blood_glucose", "Blood glucose"
    WEIGHT = "weight", "Weight"
    HEART_RATE = "heart_rate", "Heart rate"
    SPO2 = "spo2", "Oxygen saturation (SpO2)"
    TEMPERATURE = "temperature", "Body temperature"


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
class NotificationType(models.TextChoices):
    MEDICINE_DUE = "medicine_due", "Medicine due"
    DOSE_MISSED = "dose_missed", "Dose missed"
    DOSE_TAKEN = "dose_taken", "Dose taken"
    DAILY_SUMMARY = "daily_summary", "Daily summary"
    CARE_INVITATION = "care_invitation", "Care invitation"
    CARE_ACCEPTED = "care_accepted", "Care invitation accepted"
    SYSTEM = "system", "System"


class NotificationChannel(models.TextChoices):
    IN_APP = "in_app", "In-app"
    EMAIL = "email", "Email"
    BROWSER = "browser", "Browser"
