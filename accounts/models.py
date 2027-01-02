"""Database models for the Medigurdian elderly care platform.

Existing models (UserProfile, EmergencyContact, Medicine, MedicineTime,
MedicineStatus, MedicineDoseLog, Prescription) are preserved for backwards
compatibility with migrations 0001–0010 and existing production records.
New capabilities are added either as nullable columns on those models or as new
related models, so no historical data is destroyed.
"""

import secrets
from datetime import datetime, timedelta

from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models, transaction
from django.utils import timezone

from . import constants

# A dose becomes "missed" this many hours after its scheduled time.
DOSE_GRACE_HOURS = 4
# Doses taken within this many minutes of the schedule count as "on time".
DOSE_ON_TIME_GRACE_MINUTES = 15


class UserProfile(models.Model):
    """
    User profile with additional information.
    OneToOne relationship with Django's User model.
    """
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    profile_image = models.ImageField(
        upload_to='profile_images/',
        null=True,
        blank=True,
        help_text="User's profile picture"
    )
    phone_number = models.CharField(
        max_length=20,
        blank=True,
        help_text="User's phone number"
    )
    date_of_birth = models.DateField(
        null=True,
        blank=True,
        help_text="User's date of birth"
    )
    emergency_note = models.TextField(
        blank=True,
        help_text="Important medical information shown on the emergency screen"
    )
    role = models.CharField(
        max_length=20,
        choices=constants.Role.choices,
        default=constants.Role.ELDERLY,
        help_text="Determines which parts of Medigurdian the user can access",
    )
    avatar_url = models.URLField(
        blank=True,
        help_text="Optional external avatar (e.g. Google profile picture)",
    )
    blood_group = models.CharField(
        max_length=8,
        blank=True,
        help_text="Optional blood group, shown on the emergency screen",
    )
    # 🆕 Streak tracking for health metrics
    current_streak = models.IntegerField(
        default=0,
        help_text="Current consecutive days of perfect adherence"
    )
    best_streak = models.IntegerField(
        default=0,
        help_text="Best consecutive days of perfect adherence achieved"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile of {self.user.username}"

    class Meta:
        verbose_name = "User Profile"
        verbose_name_plural = "User Profiles"

    @property
    def is_elderly(self):
        return self.role == constants.Role.ELDERLY

    @property
    def role_label(self):
        return self.get_role_display()

    def get_profile_image_url(self):
        """Return profile image URL or None if not set."""
        if self.profile_image:
            return self.profile_image.url
        return None

    def has_profile_image(self):
        """Check if user has uploaded a profile image."""
        return bool(self.profile_image)


class CareTeamQuerySet(models.QuerySet):
    """Query helpers shared by models that are owned by an elderly user."""

    def for_owner(self, owner):
        return self.filter(user=owner)


class EmergencyContact(models.Model):
    """A person to contact in an emergency, ordered by priority.

    ``priority`` is kept for backwards compatibility (views/templates already
    use it).  ``is_primary`` is derived from the lowest priority contact and is
    kept in sync by :meth:`save` so templates and notifications have a single
    authoritative primary contact without a second query.
    """

    RELATIONSHIP_CHOICES = [
        ("spouse", "Spouse"),
        ("child", "Son / Daughter"),
        ("parent", "Parent"),
        ("sibling", "Sibling"),
        ("grandchild", "Grandchild"),
        ("caregiver", "Caregiver"),
        ("doctor", "Doctor"),
        ("neighbour", "Neighbour"),
        ("friend", "Friend"),
        ("other", "Other"),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="emergency_contacts")
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20)
    relationship = models.CharField(
        max_length=20, choices=RELATIONSHIP_CHOICES, blank=True, default="other"
    )
    email = models.EmailField(blank=True)
    priority = models.IntegerField(default=1, validators=[MinValueValidator(1)])
    is_primary = models.BooleanField(default=False)
    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    objects = CareTeamQuerySet.as_manager()

    class Meta:
        ordering = ["priority", "id"]
        indexes = [models.Index(fields=["user", "priority"])]
        # Priorities are renumbered by the service layer; no DB unique constraint
        # is used so that pre-existing rows with duplicate priorities still migrate.

    def __str__(self):
        return f"{self.user.username} - {self.name}"

    @transaction.atomic
    def save(self, *args, **kwargs):
        if not self.priority:
            self.priority = 1
        super().save(*args, **kwargs)
        primary = self.sync_primary_flag(self.user_id)
        self.is_primary = bool(primary and primary.pk == self.pk)

    @classmethod
    def sync_primary_flag(cls, user):
        """Exactly one contact per user is flagged primary (the lowest priority)."""
        primary = (
            cls.objects.filter(user=user).order_by("priority", "id").first()
        )
        cls.objects.filter(user=user).exclude(pk=getattr(primary, "pk", None)).update(
            is_primary=False
        )
        if primary and not primary.is_primary:
            cls.objects.filter(pk=primary.pk).update(is_primary=True)
            primary.is_primary = True
        return primary

    @property
    def tel_link(self):
        cleaned = "".join(ch for ch in self.phone if ch.isdigit() or ch == "+")
        return f"tel:{cleaned}"


class Medicine(models.Model):

    FREQUENCY_CHOICES = [
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('custom_week', 'Custom Days'),
    ]

    STATUS_CHOICES = [
        ('active', 'Active'),
        ('paused', 'Paused'),
        ('completed', 'Completed'),
    ]

    CLASSIFICATION_CHOICES = [
        ('Unclassified', 'Unclassified'),
        ('Antibiotic', 'Antibiotics'),
        ('Antidiabetic', 'Antidiabetics'),
        ('Antifungal', 'Antifungal'),
        ('Anti-Inflammatory', 'Anti-Inflammatory'),
        ('Antiviral', 'Antiviral'),
        ('Anti-Hypertensive', 'Anti-Hypertensive'),
        ('Tuberculosis', 'Tuberculosis'),
        ('Narcotic', 'Narcotic'),
        ('Barbiturate', 'Barbiturates'),
        ('Analgesic', 'Analgesic'),
        ('Local Anesthetic', 'Local Anesthetics'),
        ('Anti-Arrhythmic', 'Anti-Arrhythmics'),
        ('Anti-Asthmatic', 'Anti-Asthmatics'),
        ('Anti-Epileptic', 'Anti-Epileptics'),
        ('Anti-Malarial', 'Anti-Malarial'),
        ('Anti-Psychotic', 'Anti-Psychotic'),
        ('Diuretic', 'Diuretics'),
        ('UTI Drug', 'UTI Drugs'),
        ('Proton Pump Inhibitor', 'Proton Pump Inhibitors'),
        ('Anti-Emetic', 'Anti-Emetic'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE)

    name = models.CharField(max_length=100)

    # 🆕 Drug classification system
    drug_classification = models.CharField(
        max_length=30,
        choices=CLASSIFICATION_CHOICES,
        default='Unclassified',
        help_text="Drug classification category"
    )

    

    # Dosage (added in migration 0011 — nullable so existing records survive)
    dosage_amount = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text="Amount taken per dose, e.g. 500",
    )
    dosage_unit = models.CharField(
        max_length=12,
        choices=constants.UNIT_CHOICES,
        default="mg",
        help_text="Unit for the dosage amount",
    )

    frequency_type = models.CharField(
        max_length=20,
        choices=FREQUENCY_CHOICES,
        default='daily'
    )

    # 🔥 NEW — Daily dose count
    dose_per_day = models.IntegerField(
        default=1,
        help_text="How many times per day"
    )

    # For weekly/custom
    days_of_week = models.CharField(
        max_length=50,
        blank=True,
        help_text="Mon,Wed,Fri"
    )

    start_date = models.DateField(
        default=timezone.localdate,
        help_text="First day this medicine is taken",
    )

    duration_days = models.IntegerField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)

    food_timing = models.CharField(
        max_length=20,
        choices=[
            ("Before Food", "Before Food"),
            ("After Food", "After Food"),
        ]
    )

    notes = models.TextField(blank=True)

    special_instructions = models.TextField(
        blank=True,
        help_text="e.g. Do not crush, take with plenty of water",
    )

    prescription = models.ForeignKey(
        'Prescription',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='medicines',
        help_text="Optional prescription image this medicine was added from",
    )

    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default='active'
    )

    # 🆕 Reminder toggle
    is_reminder_enabled = models.BooleanField(
        default=True,
        help_text="Enable or disable reminders for this medicine"
    )

    # 🔥 NEW — Next due time for dose tracking
    next_due_time = models.TimeField(
        null=True,
        blank=True,
        help_text="Next scheduled time to take this medicine"
    )

    last_taken_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        ordering = ["name"]
        indexes = [
            models.Index(fields=["user", "status"]),
            models.Index(fields=["user", "name"]),
        ]

    def __str__(self):
        return self.name

    # -- presentation helpers ------------------------------------------------
    @property
    def dosage_display(self):
        if self.dosage_amount is None:
            return "Dosage not recorded"
        amount = f"{self.dosage_amount.normalize():f}"
        return f"{amount} {self.dosage_unit}"

    @property
    def is_active(self):
        return self.status == constants.MedicineStatus.ACTIVE

    @property
    def active_days(self):
        """Weekday abbreviations (Mon..Sun) this medicine is scheduled for."""
        if self.frequency_type == "daily":
            return [day for day, _ in constants.WEEKDAYS]
        if self.frequency_type == "weekly":
            return [self.start_date.strftime("%a")]
        selected = [part.strip()[:3].title() for part in self.days_of_week.split(",")]
        return [day for day in selected if day in dict(constants.WEEKDAYS)]

    def occurs_on(self, day):
        """True if this medicine is scheduled on the given ``date``."""
        if self.start_date and day < self.start_date:
            return False
        if self.end_date and day > self.end_date:
            return False
        return day.strftime("%a") in self.active_days

    @property
    def schedule_times(self):
        """Ordered list of ``datetime.time`` reminder times for this medicine."""
        return [item.time for item in self.times.all().order_by("time")]

    def schedule_summary(self):
        times = ", ".join(t.strftime("%I:%M %p").lstrip("0") for t in self.schedule_times)
        return times or "No reminder times set"



class MedicineTime(models.Model):
    medicine = models.ForeignKey(
        Medicine,
        on_delete=models.CASCADE,
        related_name='times'
    )
    time = models.TimeField()

    def __str__(self):
        return f"{self.medicine.name} @ {self.time}"


class MedicineStatus(models.Model):
    medicine_time = models.ForeignKey(
        'MedicineTime',
        on_delete=models.CASCADE,
        related_name='statuses'
    )
    date = models.DateField()
    is_taken = models.BooleanField(default=False)
    is_missed = models.BooleanField(default=False)

    class Meta:
        unique_together = ('medicine_time', 'date')


class MedicineDoseLog(models.Model):
    """One row per scheduled dose ("dose instance") for a medicine.

    Lifecycle
    ---------
    1. ``accounts.services.doses`` (or the ``post_save`` signal for today's
       doses) creates a Pending row for every scheduled time of an active
       medicine.
    2. The user marks it Taken / Skipped from the dashboard, or the reminder
       engine marks it Missed once the grace window has passed.
    3. Rows are never duplicated: (user, medicine, scheduled_time, date) is
       unique, and generation uses ``get_or_create``.

    The reminder engine deliberately **never** marks a dose as taken — only the
    person (or an authorised caregiver) can confirm that.
    """

    STATUS_CHOICES = constants.DoseStatus.choices

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='dose_logs')
    medicine = models.ForeignKey(Medicine, on_delete=models.CASCADE, related_name='dose_logs')

    scheduled_time = models.TimeField(help_text="Scheduled time for this dose")
    status = models.CharField(
        max_length=10, choices=STATUS_CHOICES, default=constants.DoseStatus.PENDING.value
    )
    date = models.DateField(help_text="Date this dose is scheduled")

    actual_taken_time = models.DateTimeField(
        null=True, blank=True, help_text="Actual time when the dose was taken"
    )
    # Legacy column kept in sync with actual_taken_time for old code paths.
    marked_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'medicine', 'scheduled_time', 'date')
        ordering = ['date', 'scheduled_time']
        indexes = [
            models.Index(fields=['user', 'date']),
            models.Index(fields=['medicine', 'date']),
            models.Index(fields=['status', 'date']),
            models.Index(fields=['user', 'status', 'date']),
        ]

    def __str__(self):
        return f"{self.medicine.name} - {self.date} @ {self.scheduled_time} ({self.status})"

    # -- state transitions ---------------------------------------------------
    def mark_as_taken(self, when=None):
        """Confirm the dose was taken (never called by the reminder engine)."""
        self.status = constants.DoseStatus.TAKEN.value
        self.actual_taken_time = when or timezone.now()
        self.marked_at = self.actual_taken_time
        self.save(update_fields=['status', 'actual_taken_time', 'marked_at', 'updated_at'])
        Medicine.objects.filter(pk=self.medicine_id).update(
            last_taken_at=self.actual_taken_time
        )

    def mark_as_missed(self):
        """Mark a still-pending dose as missed."""
        if self.status != constants.DoseStatus.PENDING.value:
            return
        self.status = constants.DoseStatus.MISSED.value
        self.marked_at = timezone.now()
        self.save(update_fields=['status', 'marked_at', 'updated_at'])

    def mark_as_skipped(self):
        """Record that the person deliberately skipped this dose."""
        self.status = constants.DoseStatus.SKIPPED.value
        self.marked_at = timezone.now()
        self.save(update_fields=['status', 'marked_at', 'updated_at'])

    def reset_to_pending(self):
        self.status = constants.DoseStatus.PENDING.value
        self.actual_taken_time = None
        self.marked_at = None
        self.save(update_fields=['status', 'actual_taken_time', 'marked_at', 'updated_at'])

    # -- computed helpers ----------------------------------------------------
    @property
    def scheduled_datetime(self):
        """Timezone-aware datetime of the scheduled moment."""
        naive = datetime.combine(self.date, self.scheduled_time)
        return timezone.make_aware(naive, timezone.get_current_timezone())

    def get_timing_info(self):
        """Timing details relative to the scheduled moment (for the dashboard)."""
        blank = {
            'is_on_time': False,
            'is_early': False,
            'is_late': False,
            'minutes_diff': 0,
            'status_badge': None,
            'colour': 'secondary',
        }
        if self.status != constants.DoseStatus.TAKEN.value or not self.actual_taken_time:
            return blank
        try:
            minutes_diff = int(
                (self.actual_taken_time - self.scheduled_datetime).total_seconds() / 60
            )
        except (TypeError, ValueError):
            return blank

        if abs(minutes_diff) <= DOSE_ON_TIME_GRACE_MINUTES:
            return {
                'is_on_time': True, 'is_early': False, 'is_late': False,
                'minutes_diff': minutes_diff, 'status_badge': 'On time',
                'colour': 'success',
            }
        if minutes_diff < 0:
            return {
                'is_on_time': False, 'is_early': True, 'is_late': False,
                'minutes_diff': minutes_diff,
                'status_badge': f'Taken {abs(minutes_diff)} min early',
                'colour': 'info',
            }
        return {
            'is_on_time': False, 'is_early': False, 'is_late': True,
            'minutes_diff': minutes_diff,
            'status_badge': f'Late by {minutes_diff} min',
            'colour': 'warning',
        }

    @property
    def is_overdue(self):
        """True when the dose is still pending past its grace window."""
        if self.status != constants.DoseStatus.PENDING.value:
            return False
        if not self.medicine.is_active:
            return False
        return timezone.now() > self.scheduled_datetime + timedelta(
            hours=DOSE_GRACE_HOURS
        )

    def mark_overdue(self):
        """Mark as missed when overdue; returns True when it changed status."""
        if self.is_overdue:
            self.mark_as_missed()
            return True
        return False

    @property
    def status_colour(self):
        return {
            constants.DoseStatus.TAKEN.value: 'success',
            constants.DoseStatus.MISSED.value: 'danger',
            constants.DoseStatus.SKIPPED.value: 'secondary',
        }.get(self.status, 'primary')


class Prescription(models.Model):
    """
    Stores uploaded prescription images and OCR-extracted text.
    """
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='prescriptions')
    image = models.ImageField(upload_to='prescriptions/')
    extracted_text = models.TextField(blank=True, default='')
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Prescription by {self.user.username} at {self.uploaded_at:%Y-%m-%d %H:%M}"

    class Meta:
        ordering = ['-uploaded_at']


# ===========================================================================
# Caregiver / family sharing
# ===========================================================================
class CareLink(models.Model):
    """Explicit, permission-based sharing between an elderly user and a helper.

    ``owner`` is the person whose information is shared, ``member`` is the
    family member / caregiver who may see the data.  Nothing is visible until
    the owner (or, for a redeemed invite, the invite itself) creates an
    ``ACCEPTED`` link.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        REVOKED = "revoked", "Revoked"

    owner = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="care_links_as_owner"
    )
    member = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="care_links_as_member"
    )
    relationship = models.CharField(
        max_length=50,
        blank=True,
        help_text="e.g. Daughter, Neighbour, Nurse",
    )
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING
    )
    permissions = models.JSONField(
        default=list,
        blank=True,
        help_text="List of permission keys defined in accounts.constants.Permission",
    )
    invited_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="care_links_created",
    )
    accepted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["owner__first_name", "owner__username"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "member"], name="unique_care_link_owner_member"
            ),
            models.CheckConstraint(
                condition=~models.Q(owner=models.F("member")),
                name="care_link_owner_is_not_member",
            ),
        ]
        indexes = [
            models.Index(fields=["member", "status"]),
            models.Index(fields=["owner", "status"]),
        ]

    def __str__(self):
        return f"{self.member} → {self.owner} ({self.get_status_display()})"

    def has_permission(self, permission):
        return (
            self.status == self.Status.ACCEPTED
            and permission in (self.permissions or [])
        )

    def permission_labels(self):
        return [
            constants.PERMISSION_LABELS.get(key, key)
            for key in (self.permissions or [])
        ]

    def accept(self, permissions=None):
        self.status = self.Status.ACCEPTED
        if permissions is not None:
            self.permissions = list(permissions)
        self.accepted_at = timezone.now()
        self.save(update_fields=["status", "permissions", "accepted_at", "updated_at"])

    def revoke(self):
        self.status = self.Status.REVOKED
        self.revoked_at = timezone.now()
        self.save(update_fields=["status", "revoked_at", "updated_at"])


class CareInvitation(models.Model):
    """An emailed invitation for somebody to join a care circle."""

    owner = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="care_invitations_sent"
    )
    email = models.EmailField()
    role = models.CharField(
        max_length=20,
        choices=constants.Role.choices,
        default=constants.Role.FAMILY,
    )
    relationship = models.CharField(max_length=50, blank=True)
    permissions = models.JSONField(default=list, blank=True)
    message = models.TextField(blank=True)
    token = models.CharField(max_length=64, unique=True, editable=False)
    status = models.CharField(
        max_length=10, choices=CareLink.Status.choices, default=CareLink.Status.PENDING
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="care_invitations_created",
    )
    accepted_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="care_invitations_accepted",
    )
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["email", "status"])]

    def __str__(self):
        return f"Invitation for {self.email} to {self.owner}"

    def save(self, *args, **kwargs):
        if not self.token:
            self.token = secrets.token_urlsafe(32)[:64]
        if not self.expires_at:
            self.expires_at = timezone.now() + timedelta(days=7)
        super().save(*args, **kwargs)

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at

    @property
    def is_pending(self):
        return self.status == CareLink.Status.PENDING and not self.is_expired

    def mark_accepted(self, user):
        self.status = CareLink.Status.ACCEPTED
        self.accepted_at = timezone.now()
        self.accepted_by = user
        self.save(
            update_fields=["status", "accepted_at", "accepted_by"]
        )


# ===========================================================================
# Health records
# ===========================================================================
class HealthRecord(models.Model):
    """A single health measurement or clinical note entered by the user.

    Medigurdian stores and charts these values; it never interprets them as a
    diagnosis.
    """

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="health_records"
    )
    metric = models.CharField(max_length=20, choices=constants.HealthMetric.choices)
    value = models.DecimalField(
        max_digits=7, decimal_places=2, validators=[MinValueValidator(0)]
    )
    secondary_value = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Diastolic pressure for blood pressure records",
    )
    unit = models.CharField(max_length=12, blank=True)
    measured_at = models.DateTimeField(default=timezone.now)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="health_records_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-measured_at"]
        indexes = [
            models.Index(fields=["user", "metric", "-measured_at"]),
            models.Index(fields=["user", "-measured_at"]),
        ]

    def __str__(self):
        return f"{self.get_metric_display()} {self.value}{self.unit} on {self.measured_at:%d %b %Y}"

    @property
    def display_value(self):
        if self.metric == constants.HealthMetric.BLOOD_PRESSURE and self.secondary_value:
            return f"{self.value.normalize():f}/{self.secondary_value.normalize():f}"
        return f"{self.value.normalize():f}"

    @property
    def short_metric(self):
        return {
            constants.HealthMetric.BLOOD_PRESSURE: "BP",
            constants.HealthMetric.BLOOD_GLUCOSE: "Glucose",
            constants.HealthMetric.WEIGHT: "Weight",
            constants.HealthMetric.HEART_RATE: "Heart rate",
            constants.HealthMetric.SPO2: "SpO2",
            constants.HealthMetric.TEMPERATURE: "Temperature",
        }.get(self.metric, self.metric)


class MedicalProfile(models.Model):
    """Long-lived medical background: conditions, allergies, doctors."""

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="medical_profile"
    )
    conditions = models.TextField(blank=True, help_text="Ongoing conditions")
    allergies = models.TextField(blank=True, help_text="Known allergies")
    medical_history = models.TextField(blank=True, help_text="Past surgeries / illnesses")
    doctor_name = models.CharField(max_length=120, blank=True)
    doctor_phone = models.CharField(max_length=20, blank=True)
    hospital_name = models.CharField(max_length=160, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Medical profile of {self.user.username}"

    def summary_items(self):
        """Split the free-text lists into bullet items for display."""
        return {
            "conditions": [line.strip() for line in self.conditions.splitlines() if line.strip()],
            "allergies": [line.strip() for line in self.allergies.splitlines() if line.strip()],
            "history": [line.strip() for line in self.medical_history.splitlines() if line.strip()],
        }


class MedicalDocument(models.Model):
    """An uploaded medical document (report, scan, discharge summary)."""

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="medical_documents"
    )
    title = models.CharField(max_length=150)
    document = models.FileField(upload_to="medical_documents/%Y/%m/")
    description = models.TextField(blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return self.title


# ===========================================================================
# Notifications and audit trail
# ===========================================================================
class Notification(models.Model):
    """One inbox entry; smart alerts carry a unique delivery key and expiry."""
    care_key = models.CharField(max_length=150, null=True, unique=True, editable=False)
    valid_until = models.DateTimeField(null=True, editable=False)

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="notifications"
    )
    notification_type = models.CharField(
        max_length=30, choices=constants.NotificationType.choices
    )
    title = models.CharField(max_length=150)
    message = models.TextField(blank=True)
    url = models.CharField(max_length=300, blank=True)
    channels = models.JSONField(
        default=list, blank=True, help_text="Channels already dispatched"
    )
    is_read = models.BooleanField(default=False)
    delivered_by_email = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "is_read", "-created_at"]),
        ]

    def __str__(self):
        return f"{self.title} → {self.user.username}"

    def mark_read(self):
        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            self.save(update_fields=["is_read", "read_at"])


class AuditLog(models.Model):
    """Append-only record of security-relevant actions."""

    class Action(models.TextChoices):
        LOGIN = "login", "Login"
        LOGIN_FAILED = "login_failed", "Login failed"
        LOGOUT = "logout", "Logout"
        SIGNUP = "signup", "Sign up"
        MEDICINE_CREATED = "medicine_created", "Medicine created"
        MEDICINE_UPDATED = "medicine_updated", "Medicine updated"
        MEDICINE_DELETED = "medicine_deleted", "Medicine deleted"
        DOSE_TAKEN = "dose_taken", "Dose taken"
        DOSE_SKIPPED = "dose_skipped", "Dose skipped"
        EMERGENCY_UPDATED = "emergency_updated", "Emergency contact updated"
        HEALTH_RECORD_CREATED = "health_record_created", "Health record created"
        CARE_INVITED = "care_invited", "Care member invited"
        CARE_ACCEPTED = "care_accepted", "Care access accepted"
        CARE_REVOKED = "care_revoked", "Care access revoked"
        DATA_EXPORT = "data_export", "Data exported"
        SUSPICIOUS = "suspicious", "Suspicious activity"

    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_entries",
    )
    action = models.CharField(max_length=40, choices=Action.choices)
    target = models.CharField(max_length=200, blank=True)
    detail = models.TextField(blank=True)
    target_user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_entries_about",
    )
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "-created_at"]),
            models.Index(fields=["action", "-created_at"]),
        ]

    def __str__(self):
        return f"{self.get_action_display()} by {self.user or 'anonymous'}"


# ===========================================================================
# AI assistant transcript
# ===========================================================================
class AssistantConversation(models.Model):
    """A conversation with the Medigurdian assistant (educational only)."""

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="assistant_conversations"
    )
    title = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return self.title or f"Conversation {self.pk}"


class AssistantMessage(models.Model):
    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"
        SYSTEM = "system", "System"

    conversation = models.ForeignKey(
        AssistantConversation, on_delete=models.CASCADE, related_name="messages"
    )
    role = models.CharField(max_length=10, choices=Role.choices)
    content = models.TextField()
    provider = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.role}: {self.content[:40]}"


class PushDevice(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    fingerprint = models.CharField(max_length=64, unique=True)
    subscription = models.TextField()
    test_at = models.DateTimeField(null=True)
    test_received = models.DateTimeField(null=True)
    last_tick = models.DateTimeField(null=True)
    delivered = models.JSONField(default=list)
    show_details = models.BooleanField(default=False)


class ProfilePhoto(models.Model):
    user = models.OneToOneField(User, primary_key=True, on_delete=models.CASCADE, related_name='avatar_photo')
    data = models.BinaryField()
    updated = models.DateTimeField(auto_now=True)


class TabletStock(models.Model):
    medicine = models.OneToOneField(Medicine, related_name='stock', on_delete=models.CASCADE)
    counted_at = models.DateTimeField(default=timezone.now)
    quantity = models.DecimalField(max_digits=9, decimal_places=2, validators=[MinValueValidator(0)])
    per_dose = models.DecimalField(max_digits=6, decimal_places=2, validators=[MinValueValidator(0.01)])

    @property
    def remaining(self):
        # Recounting establishes a new baseline. Undo and repeat Taken are idempotent.
        used = self.medicine.dose_logs.filter(
            status=constants.DoseStatus.TAKEN, actual_taken_time__gte=self.counted_at
        ).count()
        return max(0, self.quantity - used * self.per_dose)


class Appointment(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="appointments")
    doctor = models.CharField(max_length=100)
    clinic = models.CharField(max_length=150, blank=True)
    starts_at = models.DateTimeField(db_index=True)
    lead_minutes = models.PositiveIntegerField(default=60, choices=[
        (15, "15 minutes before"), (60, "1 hour before"), (1440, "1 day before"),
    ])
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def remind_at(self):
        return self.starts_at - timedelta(minutes=self.lead_minutes)

    class Meta:
        ordering = ["starts_at"]
        constraints = [models.UniqueConstraint(fields=["owner", "starts_at", "doctor"], name="unique_doctor_visit")]


class MedicinePhoto(models.Model):
    medicine = models.OneToOneField(Medicine, primary_key=True, on_delete=models.CASCADE, related_name="pack_photo")
    jpeg = models.BinaryField()

