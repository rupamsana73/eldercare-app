"""Owner-only stock and appointments, permission-scoped family reminders."""
from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone

from accounts import constants as C
from accounts.models import (Appointment, CareLink, Medicine, MedicineDoseLog,
                             Notification, TabletStock, DOSE_GRACE_HOURS)
from .doses import scheduled_times_for


def active_alerts(user, now):
    return Notification.objects.filter(user=user, is_read=False,
        care_key__isnull=False, valid_until__gt=now).order_by("pk")


def issue(user, key, until, title, message, url, kind=C.NotificationType.SYSTEM):
    return Notification.objects.get_or_create(care_key=key, defaults=dict(
        user=user, title=title[:150], message=message, url=url,
        notification_type=kind, valid_until=until, channels=[C.NotificationChannel.IN_APP.value]))


def refill_due(stock, now):
    """Will there be an uncovered dose in the next 72 hours?"""
    med = stock.medicine
    remaining = stock.remaining
    stop = now + timedelta(days=3)
    slots = scheduled_times_for(med)
    done = set(med.dose_logs.filter(date__range=(now.date(), stop.date())).exclude(
        status=C.DoseStatus.PENDING).values_list('date', 'scheduled_time'))
    for offset in range(4):
        day = now.date() + timedelta(days=offset)
        if not med.occurs_on(day):
            continue
        for slot in slots:
            due = timezone.make_aware(datetime.combine(day, slot))
            if now <= due <= stop and (day, slot) not in done:
                remaining -= stock.per_dose
                if remaining < 0:
                    return True
    return False


def check_family(now):
    links = CareLink.objects.filter(status=CareLink.Status.ACCEPTED,
        member__is_active=True, owner__is_active=True).select_related("owner", "member")
    grouped = {}
    for link in links:
        if link.has_permission(C.Permission.RECEIVE_ALERTS):
            grouped.setdefault(link.owner_id, []).append(link)
    cutoff = now - timedelta(minutes=30)
    start = now - timedelta(hours=DOSE_GRACE_HOURS)
    meds = Medicine.objects.filter(user_id__in=grouped, status=C.MedicineStatus.ACTIVE,
        is_reminder_enabled=True, created_at__lte=cutoff).exclude(name__istartswith="DUMMY TEST")
    for med in meds:
        for day in {start.date(), cutoff.date()}:
            if not med.occurs_on(day):
                continue
            for slot in scheduled_times_for(med):
                due = timezone.make_aware(datetime.combine(day, slot))
                if not start < due <= cutoff or med.created_at > due:
                    continue
                with transaction.atomic():
                    dose, _ = MedicineDoseLog.objects.select_for_update().get_or_create(
                        medicine=med, user_id=med.user_id, date=day, scheduled_time=slot)
                    if dose.status != C.DoseStatus.PENDING:
                        continue
                    for cached in grouped[med.user_id]:
                        link = CareLink.objects.select_for_update().filter(pk=cached.pk).first()
                        if not link or not link.has_permission(C.Permission.RECEIVE_ALERTS):
                            continue
                        if (link.accepted_at or link.created_at) > due:
                            continue
                        person = cached.owner.get_full_name() or cached.owner.username
                        issue(cached.member, f"family:{link.pk}:{dose.pk}", due + timedelta(hours=DOSE_GRACE_HOURS),
                              "Dose not confirmed", f"{person} hasn't confirmed the {due:%d %b, %H:%M} dose. Please check in.",
                              "/notifications/", C.NotificationType.DOSE_MISSED)


def scan(now=None):
    now = timezone.localtime(now)
    for visit in Appointment.objects.filter(starts_at__gt=now, starts_at__lte=now+timedelta(days=1),
                                            owner__is_active=True).select_related("owner"):
        if visit.remind_at <= now:
            issue(visit.owner, f"visit:{visit.pk}:{visit.updated_at.timestamp()}", visit.starts_at,
                  "Upcoming appointment", f"{visit.doctor} · {timezone.localtime(visit.starts_at):%d %b, %H:%M}",
                  "/health/planner/")
    for stock in TabletStock.objects.filter(medicine__status=C.MedicineStatus.ACTIVE,
                                            medicine__user__is_active=True).select_related("medicine__user"):
        if refill_due(stock, now):
            med = stock.medicine
            key = f"refill:{med.pk}:{stock.counted_at.timestamp()}"
            issue(med.user, key, now+timedelta(days=3),
                  "Refill reminder", f"{med.name} · Check your supply for the next 3 days.",
                  "/medicine/manage/")
    check_family(now)
