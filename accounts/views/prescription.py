"""Prescription reader: OCR, medicine candidates and bulk import."""

from __future__ import annotations

import json
import logging
import re

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from accounts import constants
from accounts.forms import MedicineForm, PrescriptionUploadForm
from accounts.models import Medicine, Prescription
from accounts.services import medicines as medicine_service

logger = logging.getLogger(__name__)

MAX_SCANS_PER_DAY = 10
MAX_MEDICINES_PER_REQUEST = 25


def _scan_quota_used(user):
    return Prescription.objects.filter(
        user=user, uploaded_at__date=timezone.localdate()
    ).count()


@login_required
@require_GET
def prescription_reader_view(request):
    return render(
        request,
        "prescription/reader.html",
        {
            "form": PrescriptionUploadForm(),
            "units": constants.UNIT_CHOICES,
            "recent_prescriptions": Prescription.objects.filter(user=request.user)[:5],
            "scans_left": max(0, MAX_SCANS_PER_DAY - _scan_quota_used(request.user)),
            "ocr_available": _ocr_available(),
            "page_title": "Prescription reader",
        },
    )


def _ocr_available():
    from accounts.scan_engine import available
    return available()


@login_required
@require_POST
def prescription_process(request):
    """Upload -> OCR -> validated medicine candidates (AJAX)."""
    if _scan_quota_used(request.user) >= MAX_SCANS_PER_DAY:
        return JsonResponse(
            {
                "success": False,
                "error": f"You have reached the limit of {MAX_SCANS_PER_DAY} scans today.",
            },
            status=429,
        )

    form = PrescriptionUploadForm(request.POST, request.FILES)
    if not form.is_valid():
        return JsonResponse(
            {
                "success": False,
                "error": " ".join(
                    error for errors in form.errors.values() for error in errors
                ),
            },
            status=400,
        )

    prescription = Prescription.objects.create(
        user=request.user, image=form.cleaned_data["image"], extracted_text=""
    )

    if not _ocr_available():
        return JsonResponse(
            {
                "success": False,
                "error": (
                    "Text reading (OCR) is not installed on this server, so the photo "
                    "cannot be read automatically. You can still add medicines manually."
                ),
                "prescription_id": prescription.pk,
                "image_url": prescription.image.url,
            },
            status=503,
        )

    from accounts.ocr_processor import (
        extract_medicine_candidates,
        extract_text_with_ocr,
        fuzzy_match_medicines,
        load_medicine_dataset,
        validate_prescription,
    )

    try:
        text, ocr_available, ocr_error = extract_text_with_ocr(
            prescription.image.path, use_preprocessing=True,
            handwriting=request.POST.get("mode") == "handwriting",
        )
    except Exception:  # pragma: no cover - depends on server libraries
        logger.exception("OCR crashed for prescription %s", prescription.pk)
        text, ocr_available, ocr_error = "", False, "The image could not be processed."

    if not ocr_available or not text:
        return JsonResponse(
            {
                "success": False,
                "error": ocr_error or "No text could be read from that image.",
                "prescription_id": prescription.pk,
                "image_url": prescription.image.url,
            },
            status=400,
        )

    Prescription.objects.filter(pk=prescription.pk).update(extracted_text=text)
    valid, _ = validate_prescription(text)
    if not valid:
        return JsonResponse({
            "success": True, "review_required": True, "prescription_id": prescription.pk,
            "matches": [], "extracted_text": text[:1500],
            "message": "Could not identify medicine names reliably. Check the original before typing a name.",
        })

    candidates = [name for name in extract_medicine_candidates(text) if name][
        :MAX_MEDICINES_PER_REQUEST
    ]
    try:
        matches = fuzzy_match_medicines(
            candidates,
            medicine_dataset=load_medicine_dataset(),
            user_medicines=list(
                Medicine.objects.filter(user=request.user).values_list("name", flat=True)
            ),
            threshold=85,
        )
    except Exception:  # pragma: no cover - dataset dependent
        logger.exception("Fuzzy matching failed")
        matches = [
            {"detected": name, "matched": None, "confidence": 0} for name in candidates
        ]

    return JsonResponse(
        {
            "success": True,
            "prescription_id": prescription.pk,
            "image_url": prescription.image.url,
            "extracted_text": text[:1500],
            "detected_medicines": candidates,
            "matches": matches,
            "review_required": True,
            "message": (
                f"Found {len(candidates)} possible medicine name(s). "
                "Please check each one before adding it — OCR can misread handwriting."
            ),
        }
    )


@login_required
@require_POST
def prescription_add_medicines(request):
    """Add confirmed medicines from a prescription scan."""
    try:
        payload = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"success": False, "error": "Invalid data."}, status=400)

    def invalid(message):
        return JsonResponse({"success": False, "error": message}, status=400)

    if not isinstance(payload, dict):
        return invalid("Invalid review.")
    items = payload.get("medicines")
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_MEDICINES_PER_REQUEST:
        return invalid("Select the medicines you have checked.")
    scan_id = payload.get("prescription_id")
    if type(scan_id) is not int:
        return invalid("Please scan the prescription again.")

    with transaction.atomic():
        prescription = Prescription.objects.select_for_update().filter(
            pk=scan_id, user=request.user
        ).first()
        if not prescription or not prescription.extracted_text:
            return invalid("Please scan the prescription again.")
        forms, seen = [], set()
        for index, item in enumerate(items, 1):
            if not isinstance(item, dict) or item.get("confirmed") is not True:
                return invalid("Confirm each medicine against the prescription.")
            values = ("name", "times", "food", "amount", "unit", "start", "days")
            if not all(isinstance(item.get(k), str) and item[k].strip() for k in values):
                return invalid(f"Medicine {index}: fill in all schedule details.")
            name = re.sub(r"\s+", " ", item["name"]).strip()
            times = [t.strip() for t in item["times"].split(",")]
            if (not all(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", t) for t in times)
                    or len(set(times)) != len(times)):
                return invalid(f"Medicine {index}: use unique 24-hour times in HH:MM format.")
            if name.casefold() in seen:
                return invalid("The same medicine was selected twice.")
            seen.add(name.casefold())
            form = MedicineForm({
                "name": name, "dosage_amount": item["amount"], "dosage_unit": item["unit"],
                "frequency_type": "daily", "dose_per_day": len(times),
                "reminder_times": ", ".join(times), "food_timing": item["food"],
                "start_date": item["start"], "duration_days": item["days"],
                "is_reminder_enabled": True,
            }, user=request.user)
            if not form.is_valid():
                field = next(iter(form.errors))
                return invalid(f"Medicine {index}: {field.replace('_', ' ')} – {form.errors[field][0]}")
            if form.cleaned_data["dosage_amount"] <= 0 or not 1 <= form.cleaned_data["duration_days"] <= 3650:
                return invalid("Check the amount and number of days.")
            if form.cleaned_data["end_date"] < timezone.localdate():
                return invalid("This schedule has already ended.")
            form.instance.prescription = prescription
            forms.append(form)
        added = [medicine_service.save_medicine(form, user=request.user, actor=request.user).name for form in forms]
    return JsonResponse({"success": True, "added": added, "skipped": [],
                         "message": f"Saved {len(added)} confirmed medicine(s).",
                         "redirect": "/medicine/manage/"})


@login_required
@require_GET
def nearby_pharmacy_view(request):
    return render(request, "prescription/nearby_pharmacy.html", {"page_title": "Nearby pharmacies"})
