"""Android browser sign-in handoff and private reminder snapshots."""
import hashlib
import re
import secrets
from datetime import datetime, timedelta

from django.contrib.auth import get_user_model, login
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.models import Session
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from . import constants
from .models import Medicine, MedicineDoseLog
from .services.doses import scheduled_times_for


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
    end = today + timedelta(days=13)
    handled = set(MedicineDoseLog.objects.filter(
        user=request.user, date__range=(today, end)
    ).exclude(status=constants.DoseStatus.PENDING.value).values_list(
        'medicine_id', 'date', 'scheduled_time'))
    times = set()
    for med in Medicine.objects.filter(user=request.user,
            status=constants.MedicineStatus.ACTIVE.value, is_reminder_enabled=True):
        slots = scheduled_times_for(med)
        for offset in range(14):
            day = today + timedelta(days=offset)
            if not med.occurs_on(day):
                continue
            for slot in slots:
                when = timezone.make_aware(datetime.combine(day, slot))
                if when > now and (med.pk, day, slot) not in handled:
                    times.add(int(when.timestamp() * 1000))
    return JsonResponse({'times': sorted(times)})
