"""Health records, medical background and document uploads."""

from __future__ import annotations

import json
import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from accounts import constants
from accounts.forms import HealthRecordForm, MedicalDocumentForm, MedicalProfileForm
from accounts.models import HealthRecord, MedicalDocument, MedicalProfile
from accounts.permissions import can_view, resolve_owner
from accounts.services import audit, health as health_service

logger = logging.getLogger(__name__)


@login_required
@require_GET
def health_overview(request):
    owner = resolve_owner(request)
    if not can_view(request.user, owner, constants.Permission.VIEW_HEALTH.value):
        messages.error(request, "That health information has not been shared with you.")
        return redirect("dashboard")

    days = 90
    series = {
        metric: health_service.series_for(owner, metric, days=days)
        for metric in constants.HealthMetric.values
    }
    metrics_meta = {
        metric: {
            "label": health_service.METRIC_LABELS[metric][0],
            "unit": health_service.METRIC_UNITS[metric],
            "has_secondary": health_service.METRIC_LABELS[metric][1] is not None,
            "secondary_label": health_service.METRIC_LABELS[metric][1],
            "min": health_service.METRIC_RANGES[metric]["min"],
            "max": health_service.METRIC_RANGES[metric]["max"],
        }
        for metric in constants.HealthMetric.values
    }
    medical, _ = MedicalProfile.objects.get_or_create(user=owner)
    return render(
        request,
        "health/overview.html",
        {
            "owner": owner,
            "is_viewing_shared": owner.pk != request.user.pk,
            "can_manage": owner.pk == request.user.pk,
            "cards": health_service.metric_cards(owner),
            "series_json": series,
            "metrics_meta_json": metrics_meta,
            "recent_records": HealthRecord.objects.filter(user=owner)[:15],
            "medical": medical,
            "documents": MedicalDocument.objects.filter(user=owner)[:10],
            "stats": {
                metric: health_service.stats(owner, metric, days=30)
                for metric in constants.HealthMetric.values
            },
            "form": HealthRecordForm(),
            "page_title": "Health records",
        },
    )


@login_required
@require_POST
def add_health_record(request):
    form = HealthRecordForm(request.POST)
    if not form.is_valid():
        errors = " ".join(
            f"{field}: {' '.join(messages_) }" for field, messages_ in form.errors.items()
        )
        return JsonResponse({"success": False, "error": errors.strip()}, status=400)

    record = form.save(commit=False)
    record.user = request.user
    record.created_by = request.user
    record.unit = health_service.METRIC_UNITS.get(record.metric, "")
    record.save()
    audit.log(
        request,
        "health_record_created",
        target=f"health_record:{record.pk}",
        detail=f"{record.metric} = {record.display_value} {record.unit}",
    )
    return JsonResponse(
        {
            "success": True,
            "id": record.pk,
            "metric": record.metric,
            "display": f"{record.display_value} {record.unit}".strip(),
            "message": "Reading saved. Show the trend to your doctor if you are worried.",
        }
    )


@login_required
@require_POST
def delete_health_record(request, record_id):
    record = get_object_or_404(HealthRecord, pk=record_id, user=request.user)
    record.delete()
    messages.success(request, "Reading deleted.")
    return redirect("health_overview")


@login_required
@require_GET
def health_series_api(request, metric):
    owner = resolve_owner(request)
    if metric not in constants.HealthMetric.values:
        return JsonResponse({"success": False, "error": "Unknown metric"}, status=404)
    if not can_view(request.user, owner, constants.Permission.VIEW_HEALTH.value):
        return JsonResponse({"success": False, "error": "Not permitted"}, status=403)
    try:
        days = int(request.GET.get("days", 90))
    except (TypeError, ValueError):
        days = 90
    days = max(7, min(days, 365))
    return JsonResponse(
        {"success": True, "series": health_service.series_for(owner, metric, days=days)}
    )


@login_required
@require_POST
def save_medical_profile(request):
    instance, _ = MedicalProfile.objects.get_or_create(user=request.user)
    form = MedicalProfileForm(request.POST, instance=instance)
    if not form.is_valid():
        messages.error(request, "Please check the medical background form.")
        return redirect("health_overview")
    form.save()
    messages.success(request, "Medical background saved.")
    return redirect("health_overview")


@login_required
@require_POST
def upload_document(request):
    form = MedicalDocumentForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, " ".join(
            error for errors in form.errors.values() for error in errors
        ))
        return redirect("health_overview")
    document = form.save(commit=False)
    document.user = request.user
    document.save()
    messages.success(request, "Document uploaded.")
    return redirect("health_overview")


@login_required
@require_POST
def delete_document(request, document_id):
    document = get_object_or_404(MedicalDocument, pk=document_id, user=request.user)
    document.document.delete(save=False)
    document.delete()
    messages.success(request, "Document removed.")
    return redirect("health_overview")
