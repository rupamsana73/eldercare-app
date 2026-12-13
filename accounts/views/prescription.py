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
from accounts.forms import PrescriptionUploadForm
from accounts.models import Medicine, MedicineTime, Prescription
from accounts.services import audit, doses

logger = logging.getLogger(__name__)

MAX_SCANS_PER_DAY = 10
MAX_MEDICINES_PER_REQUEST = 25
DEFAULT_TIMES = {
    1: ["08:00"],
    2: ["08:00", "20:00"],
    3: ["08:00", "14:00", "20:00"],
    4: ["08:00", "12:00", "16:00", "20:00"],
}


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
            "recent_prescriptions": Prescription.objects.filter(user=request.user)[:5],
            "scans_left": max(0, MAX_SCANS_PER_DAY - _scan_quota_used(request.user)),
            "ocr_available": _ocr_available(),
            "page_title": "Prescription reader",
        },
    )


def _ocr_available():
    """True when the Tesseract binary is present on the server."""
    import shutil

    return shutil.which("tesseract") is not None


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
            prescription.image.path, use_preprocessing=True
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
    valid, validation_error = validate_prescription(text)
    if not valid:
        return JsonResponse(
            {
                "success": False,
                "error": validation_error
                or "That image does not look like a prescription.",
                "prescription_id": prescription.pk,
                "image_url": prescription.image.url,
            },
            status=422,
        )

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

    medicines = payload.get("medicines") or []
    if not isinstance(medicines, list) or not medicines:
        return JsonResponse(
            {"success": False, "error": "No medicines were selected."}, status=400
        )
    if len(medicines) > MAX_MEDICINES_PER_REQUEST:
        return JsonResponse(
            {
                "success": False,
                "error": f"Please add at most {MAX_MEDICINES_PER_REQUEST} medicines at once.",
            },
            status=400,
        )

    prescription_id = payload.get("prescription_id")
    prescription = (
        Prescription.objects.filter(pk=prescription_id, user=request.user).first()
        if prescription_id
        else None
    )

    existing = {
        name.lower()
        for name in Medicine.objects.filter(user=request.user).values_list(
            "name", flat=True
        )
    }
    added, skipped = [], []

    for item in medicines:
        name = (item.get("name") if isinstance(item, dict) else item) or ""
        name = re.sub(r"\s+", " ", str(name)).strip()[:100]
        if len(name) < 2 or name.lower() in existing:
            skipped.append(name or "(empty)")
            continue
        try:
            dose_per_day = int(item.get("dose_per_day", 1) if isinstance(item, dict) else 1)
        except (TypeError, ValueError):
            dose_per_day = 1
        dose_per_day = max(1, min(dose_per_day, 6))
        duration = item.get("duration_days") if isinstance(item, dict) else None
        food = (item.get("food_timing") if isinstance(item, dict) else None) or "After Food"
        if food not in ("Before Food", "After Food"):
            food = "After Food"

        times = list(DEFAULT_TIMES.get(dose_per_day, DEFAULT_TIMES[4]))[:dose_per_day]
        with transaction.atomic():
            medicine = Medicine.objects.create(
                user=request.user,
                name=name,
                dose_per_day=dose_per_day,
                frequency_type="daily",
                food_timing=food,
                duration_days=duration if isinstance(duration, int) and duration > 0 else None,
                status=constants.MedicineStatus.ACTIVE.value,
                is_reminder_enabled=True,
                notes="Added from a prescription photo — please confirm against the original.",
                prescription=prescription,
            )
            MedicineTime.objects.bulk_create(
                [
                    MedicineTime(
                        medicine=medicine,
                        time=timezone.datetime.strptime(value, "%H:%M").time(),
                    )
                    for value in times
                ]
            )
            doses.refresh_medicine_doses(medicine, days_ahead=1)
        existing.add(name.lower())
        added.append(name)

    audit.log(
        request,
        "medicine_created",
        target=f"prescription:{prescription_id or '-'}",
        detail=f"Added {len(added)} medicine(s) from a prescription photo",
    )
    return JsonResponse(
        {
            "success": True,
            "added": added,
            "skipped": skipped,
            "message": (
                f"Added {len(added)} medicine(s)."
                + (f" Skipped {len(skipped)} duplicate or invalid name(s)." if skipped else "")
                + " Please check each schedule against the paper prescription."
            ),
            "redirect": "/medicine/manage/",
        }
    )


@login_required
@require_GET
def nearby_pharmacy_view(request):
    return render(request, "prescription/nearby_pharmacy.html", {"page_title": "Nearby pharmacies"})
