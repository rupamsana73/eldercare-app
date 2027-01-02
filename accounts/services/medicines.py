"""Medicine create / update / lifecycle operations."""

from __future__ import annotations

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from accounts import constants
from accounts.models import Medicine, MedicineTime

from . import audit, doses


@transaction.atomic
def save_medicine(form, *, user, actor=None):
    """Persist a validated :class:`accounts.forms.MedicineForm`.

    * reminder times are replaced atomically (no orphan duplicates)
    * today's and tomorrow's doses are regenerated without touching history
    * the ``MedicineTime`` rows removed here never owned dose logs, because dose
      logs reference the *time value*, not the row, so historical adherence is
      preserved.
    """
    medicine = form.save(commit=False)
    medicine.user = user
    if not medicine.start_date:
        medicine.start_date = timezone.localdate()
    if medicine.duration_days and not medicine.end_date:
        medicine.end_date = medicine.start_date + timedelta(days=medicine.duration_days - 1)

    is_new = medicine.pk is None
    medicine.save()
    from accounts.models import TabletStock, MedicinePhoto
    if form.cleaned_data.get("photo"):
        MedicinePhoto.objects.update_or_create(medicine=medicine, defaults={"jpeg": form.cleaned_data["photo"]})
    elif form.cleaned_data.get("remove_photo"):
        MedicinePhoto.objects.filter(medicine=medicine).delete()
    if form.cleaned_data.get("stop_tracking"):
        TabletStock.objects.filter(medicine=medicine).delete()
    elif form.cleaned_data.get("tablets_left") is not None:
        TabletStock.objects.update_or_create(medicine=medicine, defaults={
            "counted_at": timezone.now(), "quantity": form.cleaned_data["tablets_left"],
            "per_dose": form.cleaned_data["tablets_used"],
        })

    if form.cleaned_data.get("stop_tracking") or form.cleaned_data.get("tablets_left") is not None:
        user.notifications.filter(care_key__startswith=f"refill:{medicine.pk}:").update(
            valid_until=timezone.now(), is_read=True)
    parsed_times = form.cleaned_data.get("parsed_times") or []
    medicine.times.all().delete()
    MedicineTime.objects.bulk_create(
        [MedicineTime(medicine=medicine, time=value) for value in parsed_times]
    )
    if parsed_times:
        Medicine.objects.filter(pk=medicine.pk).update(next_due_time=parsed_times[0])

    doses.refresh_medicine_doses(medicine, days_ahead=1)

    audit.log(
        None,
        "medicine_created" if is_new else "medicine_updated",
        user=actor or user,
        target=f"medicine:{medicine.pk}",
        target_user=user,
        detail=f"{medicine.name} ({medicine.dosage_display})",
    )
    return medicine


@transaction.atomic
def set_status(medicine, status, *, actor=None, request=None):
    """Pause, resume or complete a medicine and sync its future doses."""
    valid = {
        constants.MedicineStatus.ACTIVE.value,
        constants.MedicineStatus.PAUSED.value,
        constants.MedicineStatus.COMPLETED.value,
    }
    if status not in valid:
        raise ValueError(f"Unknown medicine status: {status}")

    medicine.status = status
    if status == constants.MedicineStatus.COMPLETED.value:
        medicine.end_date = medicine.end_date or timezone.localdate()
    medicine.save(update_fields=["status", "end_date", "updated_at"])

    if status != constants.MedicineStatus.ACTIVE.value:
        medicine.user.notifications.filter(care_key__startswith=f"refill:{medicine.pk}:").update(
            valid_until=timezone.now(), is_read=True)
    if status == constants.MedicineStatus.ACTIVE.value:
        doses.refresh_medicine_doses(medicine, days_ahead=1)
    else:
        # Remove only future pending doses; history stays intact.
        medicine.dose_logs.filter(
            status=constants.DoseStatus.PENDING.value,
            date__gte=timezone.localdate(),
        ).delete()

    audit.log(
        request,
        "medicine_updated",
        user=actor,
        target=f"medicine:{medicine.pk}",
        target_user=medicine.user,
        detail=f"Status changed to {status}",
    )
    return medicine


@transaction.atomic
def delete_medicine(medicine, *, actor=None, request=None):
    name = medicine.name
    owner = medicine.user
    owner.notifications.filter(care_key__startswith=f"refill:{medicine.pk}:").update(
        valid_until=timezone.now(), is_read=True)
    medicine.delete()
    audit.log(
        request,
        "medicine_deleted",
        user=actor,
        target=f"medicine:{name}",
        target_user=owner,
        detail=f"Deleted medicine {name}",
    )


def duplicate_medicine(medicine, *, actor=None):
    """Create an editable copy (used by "repeat last prescription")."""
    copy = Medicine.objects.get(pk=medicine.pk)
    copy.pk = None
    copy.name = f"{medicine.name} (copy)"
    copy.status = constants.MedicineStatus.ACTIVE.value
    copy.start_date = timezone.localdate()
    copy.save()
    doses.refresh_medicine_doses(copy)
    return copy
