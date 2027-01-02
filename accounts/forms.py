"""Forms for Medigurdian.

All user input is validated here — views never read raw ``request.POST`` fields
for medical data.  Field labels and help text are deliberately plain and large
enough to read comfortably.
"""

from __future__ import annotations

import os
from datetime import date, time, timedelta

from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from . import constants
from .models import (
    CareInvitation,
    EmergencyContact,
    HealthRecord,
    MedicalDocument,
    MedicalProfile,
    Medicine,
    UserProfile,
)
from .services.health import METRIC_RANGES, METRIC_UNITS

MAX_IMAGE_BYTES = 10 * 1024 * 1024
IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
DOCUMENT_EXTENSIONS = {"pdf", "jpg", "jpeg", "png", "webp"}


def validate_upload(file_obj, allowed, max_bytes=MAX_IMAGE_BYTES, label="file"):
    """Shared upload guard: extension, size and (for images) Pillow verification."""
    if not file_obj:
        return
    extension = os.path.splitext(file_obj.name)[1].lower().lstrip(".")
    if extension not in allowed:
        raise ValidationError(
            f"Unsupported {label} type. Allowed: {', '.join(sorted(allowed))}."
        )
    if file_obj.size > max_bytes:
        raise ValidationError(
            f"The {label} is larger than {max_bytes // (1024 * 1024)} MB."
        )
    if extension in IMAGE_EXTENSIONS:
        try:
            from PIL import Image

            image = Image.open(file_obj)
            image.verify()
            file_obj.seek(0)
        except Exception as exc:  # noqa: BLE001 - any Pillow failure means invalid
            raise ValidationError("That file is not a readable image.") from exc


class UserProfileForm(forms.ModelForm):
    """Profile details available to every role."""

    class Meta:
        model = UserProfile
        fields = ["phone_number", "date_of_birth", "blood_group", "emergency_note"]
        widgets = {
            "date_of_birth": forms.DateInput(attrs={"type": "date", "class": "form-control"}),
            "phone_number": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g. +91 98765 43210"}
            ),
            "blood_group": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g. O+"}
            ),
            "emergency_note": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 4,
                    "placeholder": "Conditions, allergies or medicines responders should know",
                }
            ),
        }
        labels = {
            "emergency_note": "Important medical information",
        }

    def clean_date_of_birth(self):
        dob = self.cleaned_data.get("date_of_birth")
        if dob and dob > date.today():
            raise ValidationError("Date of birth cannot be in the future.")
        if dob and dob.year < 1900:
            raise ValidationError("Please check the year of birth.")
        return dob

    def clean_phone_number(self):
        phone = (self.cleaned_data.get("phone_number") or "").strip()
        if phone and not all(ch.isdigit() or ch in "+- ()" for ch in phone):
            raise ValidationError("Use digits, spaces, +, - and brackets only.")
        return phone


class UserProfilePhotoForm(forms.Form):
    profile_image = forms.FileField(required=True, widget=forms.FileInput(attrs={
        "accept": "image/jpeg,image/png,image/webp",
    }))

    def clean_profile_image(self):
        image = self.cleaned_data.get("profile_image")
        validate_upload(image, IMAGE_EXTENSIONS, label="photo")
        return image


class MedicineForm(forms.ModelForm):
    """Create / edit a medicine.

    Reminder times are entered as comma separated text (e.g. ``08:00, 20:00``)
    and saved as ``MedicineTime`` rows by the view's service call.
    """

    photo = forms.FileField(required=False, widget=forms.FileInput(attrs={"accept":"image/jpeg,image/png,image/webp"}))
    remove_photo = forms.BooleanField(required=False)

    def clean_photo(self):
        from .family import encode_photo
        return encode_photo(self.cleaned_data.get("photo"))

    # Stock units are independent of the prescribed strength (e.g. mg).
    tablets_left = forms.DecimalField(required=False, decimal_places=2, max_digits=9, min_value=0)
    tablets_used = forms.DecimalField(required=False, decimal_places=2, max_digits=6, min_value=0)
    stop_tracking = forms.BooleanField(required=False)

    reminder_times = forms.CharField(
        required=False,
        label="Reminder times",
        help_text="e.g. 08:00, 14:00, 20:00",
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "08:00, 20:00"}
        ),
    )
    days_of_week_select = forms.MultipleChoiceField(
        required=False,
        label="Days of the week",
        choices=constants.WEEKDAYS,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "day-checkbox"}),
        help_text="Used when the frequency is Weekly or Custom days.",
    )

    class Meta:
        model = Medicine
        fields = [
            "name",
            "dosage_amount",
            "dosage_unit",
            "frequency_type",
            "dose_per_day",
            "days_of_week",
            "start_date",
            "duration_days",
            "end_date",
            "food_timing",
            "special_instructions",
            "notes",
            "is_reminder_enabled",
        ]
        widgets = {
            "name": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g. Metformin 500"}
            ),
            "dosage_amount": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.01", "min": "0"}
            ),
            "dosage_unit": forms.Select(attrs={"class": "form-select"}),
            "frequency_type": forms.Select(attrs={"class": "form-select"}),
            "dose_per_day": forms.NumberInput(
                attrs={"class": "form-control", "min": "1", "max": "12"}
            ),
            "days_of_week": forms.HiddenInput(),
            "start_date": forms.DateInput(attrs={"type": "date", "class": "form-control"}),
            "duration_days": forms.NumberInput(
                attrs={"class": "form-control", "min": "1", "max": "3650"}
            ),
            "end_date": forms.DateInput(attrs={"type": "date", "class": "form-control"}),
            "food_timing": forms.Select(attrs={"class": "form-select"}),
            "special_instructions": forms.Textarea(
                attrs={"class": "form-control", "rows": 2}
            ),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "is_reminder_enabled": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }
        labels = {
            "dosage_amount": "Dosage amount",
            "dosage_unit": "Dosage unit",
            "dose_per_day": "Doses per day",
            "special_instructions": "Special instructions",
            "is_reminder_enabled": "Send reminders",
        }

    def __init__(self, *args, user=None, actor=None, **kwargs):
        self.actor = actor
        self.user = user
        super().__init__(*args, **kwargs)
        self.shared = bool(user and actor and user != actor)
        if self.shared:
            for field in ("tablets_used","tablets_left","stop_tracking"):
                self.fields.pop(field, None)
        if self.instance and self.instance.pk:
            self.fields["reminder_times"].initial = ", ".join(
                t.time.strftime("%H:%M") for t in self.instance.times.order_by("time")
            )
            self.fields["days_of_week_select"].initial = self.instance.active_days
        if not self.instance.pk:
            self.fields["start_date"].initial = timezone.localdate()
        self.fields["name"].widget.attrs.update({"autocomplete": "off"})

    # -- validation ---------------------------------------------------------
    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()
        if len(name) < 2:
            raise ValidationError("Please enter the medicine name.")
        if self.user and Medicine.objects.filter(
            user=self.user, name__iexact=name
        ).exclude(pk=self.instance.pk).exists():
            raise ValidationError("You already have a medicine with this name.")
        return name

    def clean_dose_per_day(self):
        value = self.cleaned_data.get("dose_per_day")
        if value is None or value < 1:
            raise ValidationError("At least one dose per day is required.")
        if value > 12:
            raise ValidationError("Please confirm the dose count with your doctor (max 12).")
        return value

    def clean(self):
        cleaned = super().clean()
        count, used = cleaned.get("tablets_left"), cleaned.get("tablets_used")
        if not cleaned.get("stop_tracking"):
            if count is not None and not used:
                self.add_error("tablets_used", "Enter the number of tablets per dose, greater than zero.")
            if used is not None and count is None:
                self.add_error("tablets_left", "Enter the current tablet count.")
        start = cleaned.get("start_date") or (self.instance.start_date if self.instance.pk else None)
        end = cleaned.get("end_date")
        duration = cleaned.get("duration_days")
        frequency = cleaned.get("frequency_type")

        if duration and not end and start:
            cleaned["end_date"] = start + timedelta(days=duration - 1)
            end = cleaned["end_date"]
        if start and end and end < start:
            self.add_error("end_date", "The end date cannot be before the start date.")

        if frequency == "custom_week":
            days = cleaned.get("days_of_week_select") or []
            if not days:
                self.add_error(
                    "days_of_week_select", "Choose at least one day for a custom schedule."
                )
            cleaned["days_of_week"] = ",".join(days)
        elif frequency == "weekly":
            if start:
                cleaned["days_of_week"] = start.strftime("%a")
        else:
            cleaned["days_of_week"] = ""

        times = self._parse_times(cleaned.get("reminder_times", ""))
        cleaned["parsed_times"] = times
        if cleaned.get("is_reminder_enabled") and not times:
            self.add_error(
                "reminder_times",
                "Add at least one reminder time, or switch reminders off.",
            )
        if len(times) != (cleaned.get("dose_per_day") or len(times)):
            # Not fatal: users may add a time later, but warn them.
            pass
        return cleaned

    @staticmethod
    def _parse_times(raw):
        parsed = []
        for chunk in (raw or "").replace(";", ",").split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            value = None
            for fmt in ("%H:%M", "%H", "%I:%M %p", "%I:%M%p", "%I %p", "%I%p"):
                try:
                    value = timezone.datetime.strptime(chunk.upper(), fmt).time()
                    break
                except ValueError:
                    continue
            if value is None:
                raise ValidationError(
                    f"'{chunk}' is not a valid time. Use 24-hour format such as 08:00."
                )
            parsed.append(value)
        return sorted(set(parsed))


class EmergencyContactForm(forms.ModelForm):
    class Meta:
        model = EmergencyContact
        fields = ["name", "relationship", "phone", "email", "priority", "notes"]
        widgets = {
            "name": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Contact name"}
            ),
            "relationship": forms.Select(attrs={"class": "form-select"}),
            "phone": forms.TextInput(
                attrs={"class": "form-control", "type": "tel", "placeholder": "+91 98765 43210"}
            ),
            "email": forms.EmailInput(
                attrs={"class": "form-control", "placeholder": "name@example.com"}
            ),
            "priority": forms.NumberInput(
                attrs={"class": "form-control", "min": "1", "max": "10"}
            ),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        if not self.instance.pk:
            next_priority = 1
            if user is not None:
                existing = EmergencyContact.objects.filter(user=user)
                next_priority = (existing.count() + 1)
            self.initial["priority"] = min(next_priority, 10)

    def clean_phone(self):
        phone = (self.cleaned_data.get("phone") or "").strip()
        digits = [ch for ch in phone if ch.isdigit()]
        if len(digits) < 6:
            raise ValidationError("Enter a phone number with at least 6 digits.")
        if len(digits) > 15:
            raise ValidationError("Phone numbers cannot have more than 15 digits.")
        if not all(ch.isdigit() or ch in "+- ()" for ch in phone):
            raise ValidationError("Use digits, spaces, +, - and brackets only.")
        return phone

    def clean_priority(self):
        priority = self.cleaned_data.get("priority") or 1
        if not 1 <= priority <= 10:
            raise ValidationError("Priority must be between 1 (first to call) and 10.")
        return priority


class HealthRecordForm(forms.ModelForm):
    """A single measurement. Units are fixed per metric so data stays comparable."""

    class Meta:
        model = HealthRecord
        fields = ["metric", "value", "secondary_value", "measured_at", "notes"]
        widgets = {
            "metric": forms.Select(attrs={"class": "form-select", "id": "id_metric"}),
            "value": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.01", "min": "0"}
            ),
            "secondary_value": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.01", "min": "0"}
            ),
            "measured_at": forms.DateTimeInput(
                attrs={"type": "datetime-local", "class": "form-control"}
            ),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }
        labels = {
            "value": "Reading",
            "secondary_value": "Diastolic (blood pressure only)",
            "measured_at": "Measured at",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["measured_at"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"]
        if not self.instance.pk:
            self.fields["measured_at"].initial = timezone.localtime().strftime(
                "%Y-%m-%dT%H:%M"
            )

    def clean(self):
        cleaned = super().clean()
        metric = cleaned.get("metric")
        value = cleaned.get("value")
        secondary = cleaned.get("secondary_value")
        bounds = METRIC_RANGES.get(metric, {})

        if value is not None and bounds:
            if not bounds["min"] <= float(value) <= bounds["max"]:
                self.add_error(
                    "value",
                    f"That reading looks out of range. Please check the number "
                    f"(expected {bounds['min']}–{bounds['max']}).",
                )

        if metric == constants.HealthMetric.BLOOD_PRESSURE:
            if secondary is None:
                self.add_error("secondary_value", "Add the diastolic (lower) number.")
            elif bounds and not bounds["secondary_min"] <= float(secondary) <= bounds["secondary_max"]:
                self.add_error("secondary_value", "That diastolic reading looks out of range.")
            elif value is not None and float(secondary) > float(value):
                self.add_error(
                    "secondary_value",
                    "The diastolic number is usually lower than the systolic number.",
                )
        else:
            cleaned["secondary_value"] = None

        if cleaned.get("measured_at") and cleaned["measured_at"] > timezone.now() + timedelta(
            minutes=5
        ):
            self.add_error("measured_at", "The measurement time cannot be in the future.")

        cleaned["unit"] = METRIC_UNITS.get(metric, "")
        return cleaned


class MedicalProfileForm(forms.ModelForm):
    class Meta:
        model = MedicalProfile
        fields = [
            "conditions",
            "allergies",
            "medical_history",
            "doctor_name",
            "doctor_phone",
            "hospital_name",
        ]
        widgets = {field: forms.Textarea(attrs={"class": "form-control", "rows": 3})
                   for field in ("conditions", "allergies", "medical_history")}
        labels = {
            "conditions": "Ongoing conditions (one per line)",
            "allergies": "Allergies (one per line)",
            "medical_history": "Past illnesses or operations (one per line)",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in ("doctor_name", "doctor_phone", "hospital_name"):
            self.fields[field].widget.attrs.update({"class": "form-control"})


class MedicalDocumentForm(forms.ModelForm):
    class Meta:
        model = MedicalDocument
        fields = ["title", "document", "description"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "document": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }

    def clean_document(self):
        document = self.cleaned_data.get("document")
        validate_upload(document, DOCUMENT_EXTENSIONS, label="document")
        return document


class CareInviteForm(forms.Form):
    email = forms.EmailField(
        label="Their email address",
        widget=forms.EmailInput(
            attrs={"class": "form-control", "placeholder": "family@example.com"}
        ),
    )
    role = forms.ChoiceField(
        label="They are my",
        choices=[
            (constants.Role.FAMILY, "Family member"),
            (constants.Role.CAREGIVER, "Caregiver"),
        ],
        widget=forms.Select(attrs={"class": "form-select"}),
        initial=constants.Role.FAMILY,
    )
    relationship = forms.CharField(
        required=False,
        label="Relationship",
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "e.g. Daughter, Nurse"}
        ),
    )
    permissions = forms.MultipleChoiceField(
        label="They can see",
        choices=constants.Permission.choices,
        initial=constants.DEFAULT_SHARED_PERMISSIONS,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "permission-checkbox"}),
    )
    message = forms.CharField(
        required=False,
        label="Personal message (optional)",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )

    def clean_permissions(self):
        permissions = self.cleaned_data.get("permissions") or []
        if not permissions:
            raise ValidationError("Choose at least one thing to share.")
        if not set(permissions).issubset(constants.READ_ONLY_PERMISSIONS):
            raise ValidationError("One of the selected permissions is not allowed.")
        return permissions


class CarePermissionsForm(forms.Form):
    permissions = forms.MultipleChoiceField(
        label="Shared information",
        choices=list(constants.PERMISSION_LABELS.items()),
        widget=forms.CheckboxSelectMultiple(attrs={"class": "permission-checkbox"}),
    )

    def clean_permissions(self):
        permissions = self.cleaned_data.get("permissions") or []
        if "manage_medicines" in permissions and "view_medicines" not in permissions:
            permissions.append("view_medicines")
        return permissions


class AssistantQuestionForm(forms.Form):
    question = forms.CharField(
        label="Your question",
        max_length=1000,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "e.g. What does 'after food' mean on my medicine?",
            }
        ),
    )

    def clean_question(self):
        question = (self.cleaned_data.get("question") or "").strip()
        if len(question) < 2:
            raise ValidationError("Please write a slightly longer question.")
        return question


class PrescriptionUploadForm(forms.Form):
    """Upload a prescription photo for OCR processing."""

    image = forms.ImageField(
        widget=forms.FileInput(
            attrs={
                "accept": "image/jpeg,image/png,image/webp",
                "id": "prescription-file-input",
                "class": "form-control",
            }
        ),
        help_text="A clear photo of the prescription (JPG, PNG or WebP, max 10 MB).",
    )

    def clean_image(self):
        image = self.cleaned_data.get("image")
        validate_upload(image, IMAGE_EXTENSIONS, label="prescription photo")
        return image


class PrescriptionMedicineForm(forms.Form):
    """Used by the prescription reader to confirm OCR candidates."""

    medicine_name = forms.CharField(
        max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    dose_per_day = forms.IntegerField(
        min_value=1,
        max_value=12,
        initial=1,
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )
    duration_days = forms.IntegerField(
        min_value=1,
        max_value=3650,
        required=False,
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )


class DateRangeForm(forms.Form):
    """Small range picker used by charts and exports."""

    RANGE_CHOICES = [("7", "Last 7 days"), ("30", "Last 30 days"), ("90", "Last 90 days")]

    range = forms.ChoiceField(
        choices=RANGE_CHOICES,
        required=False,
        initial="30",
        widget=forms.Select(attrs={"class": "form-select form-select-sm"}),
    )

    def get_days(self):
        return int(self.cleaned_data.get("range") or 30)


__all__ = [
    "AssistantQuestionForm",
    "CareInviteForm",
    "CarePermissionsForm",
    "DateRangeForm",
    "EmergencyContactForm",
    "HealthRecordForm",
    "MedicalDocumentForm",
    "MedicalProfileForm",
    "MedicineForm",
    "PrescriptionUploadForm",
    "PrescriptionMedicineForm",
    "UserProfileForm",
    "UserProfilePhotoForm",
    "CareInvitation",
    "validate_upload",
]
