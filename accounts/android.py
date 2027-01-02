"""Android browser sign-in handoff and private reminder snapshots."""
import hashlib
import re
import secrets
from datetime import datetime, timedelta

from django.contrib.auth import get_user_model, login
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.models import Session
from django.core import signing
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from . import constants
from .models import DOSE_GRACE_HOURS, Medicine, MedicineDoseLog
from .services.doses import scheduled_times_for, mark_dose


@never_cache
@require_GET
def browser(request, challenge):
    if not re.fullmatch('[a-f0-9]{64}', challenge):
        return HttpResponse(status=400)
    if not request.user.is_authenticated:
        return redirect('/accounts/google/login/?next=' + request.path)
    # A separate, non-authenticated DB entry. Its key alone cannot sign anyone in.
    ticket = SessionStore()
    ticket['android_challenge'] = challenge
    ticket['owner'] = request.user.pk
    ticket['auth_stamp'] = request.user.get_session_auth_hash()
    ticket.set_expiry(120)
    ticket.create()
    return render(request, 'android_return.html', {'code': ticket.session_key})


@never_cache
@require_POST
def exchange(request):
    verifier = request.POST.get('verifier', '')
    code = request.POST.get('code', '')
    if not re.fullmatch('[a-f0-9]{64}', verifier) or not re.fullmatch('[a-z0-9]{32}', code):
        return HttpResponse(status=400)
    challenge = hashlib.sha256(verifier.encode()).hexdigest()
    with transaction.atomic():
        ticket = Session.objects.select_for_update().filter(
            session_key=code, expire_date__gt=timezone.now()).first()
        data = ticket.get_decoded() if ticket else {}
        if not secrets.compare_digest(data.get('android_challenge', ''), challenge):
            return redirect('account_login')
        user = get_user_model().objects.filter(pk=data['owner'], is_active=True).first()
        if not user or not secrets.compare_digest(user.get_session_auth_hash(), data['auth_stamp']):
            return redirect('account_login')
        ticket.delete()
    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    return redirect('dashboard')


@never_cache
@require_GET
def schedule(request):
    if not request.user.is_authenticated:
        return JsonResponse({}, status=401)
    now = timezone.now()
    today = timezone.localdate(now)
    detailed = request.GET.get('actions') == '1'
    earliest = now - timedelta(hours=DOSE_GRACE_HOURS)
    first = timezone.localdate(earliest) if detailed else today
    items = {}
    end = today + timedelta(days=13)
    handled = set(MedicineDoseLog.objects.filter(
        user=request.user, date__range=(first, end)
    ).exclude(status=constants.DoseStatus.PENDING.value).values_list(
        'medicine_id', 'date', 'scheduled_time'))
    times = set()
    for med in Medicine.objects.filter(user=request.user,
            status=constants.MedicineStatus.ACTIVE.value, is_reminder_enabled=True).prefetch_related("times"):
        slots = scheduled_times_for(med)
        for offset in range((end-first).days + 1):
            day = first + timedelta(days=offset)
            if not med.occurs_on(day):
                continue
            for slot in slots:
                when = timezone.make_aware(datetime.combine(day, slot))
                if when <= earliest or (med.pk, day, slot) in handled:
                    continue
                stamp = int(when.timestamp() * 1000)
                if when > now:
                    times.add(stamp)
                if detailed:
                    key = dose_key(med, stamp)
                    items[key] = dict(at=stamp, name=med.name, dose=med.dosage_display)
    payload = {}
    if detailed and request.GET.get("offline") == "1":
        payload["through"] = int(timezone.make_aware(
            datetime.combine(end + timedelta(days=1), datetime.min.time())
        ).timestamp() * 1000) - 1
        payload["completed"] = {}
        logs = MedicineDoseLog.objects.filter(
            user=request.user, date=today, status=constants.DoseStatus.TAKEN.value,
            medicine__user=request.user, actual_taken_time__isnull=False
        ).select_related("medicine").order_by("scheduled_time")
        for log in logs:
            stamp = int(log.scheduled_datetime.timestamp() * 1000)
            payload["completed"][dose_key(log.medicine, stamp)] = dict(
                at=stamp, name=log.medicine.name, dose=log.medicine.dosage_display,
                saved=int(log.actual_taken_time.timestamp()*1000))
    if detailed and request.GET.get("care") == "1":
        from .services.smart import active_alerts
        # Only V10 clients distinguish appointment alarms from medicine actions.
        alerts = {}
        for visit in request.user.appointments.filter(starts_at__gt=now, starts_at__lte=now+timedelta(days=14)):
            key = f"visit:{visit.pk}:{visit.updated_at.timestamp()}"
            stamp = int(visit.remind_at.timestamp()*1000)
            if visit.remind_at > now:
                times.add(stamp)
                items[key] = dict(at=stamp, care=True)
            else:
                alerts[key] = "visit"
        for alert in active_alerts(request.user, now):
            alerts[alert.care_key] = alert.care_key.split(':')[0]
        payload["alerts"] = alerts
    payload['times'] = sorted(times)
    if detailed:
        payload['items'] = items
    return JsonResponse(payload)


def dose_key(med, stamp):
    label = hashlib.sha256((med.name + '|' + med.dosage_display).encode()).hexdigest()
    return signing.Signer(salt='android-dose-v1').sign_object([med.user_id, med.pk, stamp, label])


@never_cache
@require_POST
@transaction.atomic
def taken(request):
    if not request.user.is_authenticated:
        return HttpResponse(status=401)
    key = request.POST.get('key', '')
    try:
        owner, pk, stamp, _ = signing.Signer(salt='android-dose-v1').unsign_object(key)
    except (signing.BadSignature, ValueError, TypeError):
        return HttpResponse(status=400)
    if owner != request.user.pk:
        return HttpResponse(status=403)
    when = datetime.fromtimestamp(stamp / 1000, tz=timezone.get_current_timezone())
    day, slot = when.date(), when.time()
    med = Medicine.objects.select_for_update().filter(pk=pk, user=request.user,
        status=constants.MedicineStatus.ACTIVE.value, is_reminder_enabled=True).first()
    now = timezone.now()
    recorded = now
    if "taken_ms" in request.POST:
        value = request.POST["taken_ms"]
        if not re.fullmatch(r"[0-9]{13}", value):
            return HttpResponse(status=400)
        recorded = datetime.fromtimestamp(int(value) / 1000, tz=timezone.get_current_timezone())
        if recorded > now or recorded < now - timedelta(days=14):
            return HttpResponse(status=409)
    if (not med or dose_key(med, stamp) != key or not med.occurs_on(day)
            or slot not in scheduled_times_for(med)
            or not recorded - timedelta(hours=DOSE_GRACE_HOURS) < when <= recorded):
        return HttpResponse(status=409)
    log, _ = MedicineDoseLog.objects.select_for_update().get_or_create(
        user=request.user, medicine=med, date=day, scheduled_time=slot,
        defaults={'status': constants.DoseStatus.PENDING.value})
    if log.status == constants.DoseStatus.TAKEN.value:
        return HttpResponse(status=204)
    # A phone may reconnect after the automatic missed-dose sweep.
    late_sync = ("taken_ms" in request.POST and log.status == constants.DoseStatus.MISSED.value
                 and log.marked_at and log.marked_at >= when + timedelta(hours=DOSE_GRACE_HOURS))
    if log.status != constants.DoseStatus.PENDING.value and not late_sync:
        return HttpResponse(status=409)
    mark_dose(log, constants.DoseStatus.TAKEN.value, actor=request.user, taken_at=recorded)
    return HttpResponse(status=204)
