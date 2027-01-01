"""Opt-in device reminders. Keep health data off the lock screen."""
import base64
import hashlib
import json
import logging
import re
from datetime import timedelta
from pathlib import Path
from threading import Timer

import jwt
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric import ec
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import close_old_connections, transaction
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from .models import PushDevice, MedicineDoseLog
from .services import doses
from . import constants

log = logging.getLogger(__name__)
issuer = 'https://token.actions.githubusercontent.com'
keys = jwt.PyJWKClient(issuer + '/.well-known/jwks', timeout=6)
repo = 'rupamsana73/eldercare-app'


def worker(request):
    return HttpResponse(Path(__file__).with_name('care-worker.js').read_text(encoding='utf8'),
                        content_type='application/javascript', headers={'Cache-Control': 'no-cache'})


def secret(label):
    return salted_hmac('care-push-v1', label, algorithm='sha256').digest()


def cipher():
    return Fernet(base64.urlsafe_b64encode(secret('device')))


def vapid():
    return ec.derive_private_key(int.from_bytes(secret('vapid'), 'big'), ec.SECP256R1())


def encode(data):
    return base64.urlsafe_b64encode(data).decode().rstrip('=')


def valid(info):
    if not isinstance(info, dict) or not isinstance(info.get('keys'), dict):
        return False
    url = info.get('endpoint')
    return (isinstance(url, str) and len(url) < 3072 and
            re.fullmatch(r'https://(?:fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com|(?:[a-z0-9-]+\.)?push\.apple\.com|[a-z0-9-]+\.notify\.windows\.com)/[a-zA-Z0-9/_:.=%~+-]*(?:\?[a-zA-Z0-9/_:.=%~+&?-]+)?', url)
            and all(re.fullmatch(r'[a-zA-Z0-9_-]{%d}' % n, str(info['keys'].get(k, '')))
                    for k, n in [('auth', 22), ('p256dh', 87)]))


@login_required
@require_POST
def device(request):
    if len(request.body) > 4096:
        return HttpResponse(status=400)
    try:
        body = json.loads(request.body)
        action, info = body['action'], body['subscription']
    except (ValueError, KeyError, TypeError):
        return HttpResponse(status=400)
    pub = encode(vapid().public_key().public_bytes(ser.Encoding.X962, ser.PublicFormat.UncompressedPoint))
    if action == 'status' and info is None:
        return JsonResponse(dict(key=pub, enabled=False))
    if not valid(info):
        return HttpResponse(status=400)
    fp = hashlib.sha256(info['endpoint'].encode()).hexdigest()
    rows = PushDevice.objects.filter(user=request.user, fingerprint=fp)
    if action == 'enable':
        if not rows.exists() and PushDevice.objects.filter(user=request.user).count() >= 10:
            return HttpResponse(status=429)
        PushDevice.objects.update_or_create(fingerprint=fp, defaults={
            'user': request.user, 'subscription': cipher().encrypt(json.dumps(info).encode()).decode(),
            'test_at': None, 'test_received': None, 'show_details': body.get('details') is True, 'delivered': [], 'last_tick': None})
    elif action == 'disable':
        rows.delete()
    elif action in ('details-on', 'details-off'):
        if not rows.update(show_details=action == 'details-on'):
            return HttpResponse(status=404)
    elif action == 'test':
        with transaction.atomic():
            row = rows.select_for_update().first()
            if not row:
                return HttpResponse(status=404)
            if row.test_at and row.test_at > timezone.now() - timedelta(minutes=1):
                return HttpResponse(status=429)
            row.test_at = timezone.now()
            row.test_received = None
            row.save()
            timer = Timer(25, test_send, args=(row.pk, row.test_at))
            timer.daemon = True
            transaction.on_commit(timer.start)
    elif action != 'status':
        return HttpResponse(status=400)
    row = rows.first()
    return JsonResponse(dict(key=pub, enabled=bool(row), details=bool(row and row.show_details), received=bool(row and row.test_received),
                             sent=bool(row and row.delivered and MedicineDoseLog.objects.filter(
                                 user=request.user, pk__in=row.delivered, date=timezone.localdate()).exists()), checked=row.last_tick if row else None))


def send(row, payload, ttl):
    from pywebpush import webpush, WebPushException
    private = vapid().private_bytes(ser.Encoding.DER, ser.PrivateFormat.PKCS8, ser.NoEncryption())
    try:
        webpush(subscription_info=json.loads(cipher().decrypt(row.subscription.encode())),
                data=json.dumps(payload), vapid_private_key=encode(private),
                vapid_claims={'sub': 'mailto:rupamsana73@gmail.com'},
                ttl=ttl, timeout=6, headers={'Urgency': 'high'})
        return True
    except WebPushException as exc:
        status = getattr(exc.response, 'status_code', None)
        log.warning('Push service status %s', status)
        if status in (404, 410):
            row.delete()
        return False


def test_send(pk, stamp):
    close_old_connections()
    try:
        row = PushDevice.objects.filter(pk=pk, test_at=stamp).first()
        if row:
            token = signing.dumps([pk, stamp.isoformat()], salt='push-test')
            if send(row, {'test': token, 'preview': row.show_details}, 120):
                log.info('Device test accepted')
    except Exception as exc:
        log.warning('Device test failed %s', type(exc).__name__)
    finally:
        close_old_connections()


@csrf_exempt
@require_POST
def receipt(request):
    try:
        pk, stamp = signing.loads(request.body.decode(), salt='push-test', max_age=300)
    except (ValueError, signing.BadSignature):
        return HttpResponse(status=400)
    updated = PushDevice.objects.filter(pk=pk, test_at=stamp, test_received=None).update(test_received=timezone.now())
    if updated and 'Android' in request.headers.get('User-Agent', ''):
        log.info("Android browser confirmed test display")
    return HttpResponse(status=204)


def dispatch(pk):
    with transaction.atomic():
        row = PushDevice.objects.select_for_update(skip_locked=True).filter(pk=pk, user__is_active=True).first()
        now = timezone.now()
        if not row or (row.last_tick and row.last_tick >= now.replace(second=0, microsecond=0)):
            return
        if not row.last_tick or timezone.localdate(row.last_tick) != timezone.localdate(now):
            doses.generate_for_user(row.user)
        start, end = now - timedelta(minutes=30), now
        pending = MedicineDoseLog.objects.filter(
            user=row.user, date__range=(timezone.localdate(start), timezone.localdate(end)),
            status=constants.DoseStatus.PENDING.value, medicine__user_id=row.user_id, medicine__is_reminder_enabled=True,
            medicine__status=constants.MedicineStatus.ACTIVE.value
        ).select_related('medicine').exclude(pk__in=[pk for pk in row.delivered if pk > 0])
        due = [d for d in pending if start <= d.scheduled_datetime <= end and d.medicine.occurs_on(d.date)]
        for dose in due:
            payload = {'dose': dose.pk}
            if row.show_details:
                payload['ticket'] = signing.dumps(ticket_data(row, dose), salt='dose-push-v1')
            if not send(row, payload, 300):
                if row.pk:
                    row.save(update_fields=['delivered'])
                return bool(row.pk)
            row.delivered = (row.delivered + [dose.pk])[-500:]
        from .services.smart import active_alerts
        # Negative IDs separate care alerts from medicine log IDs.
        for alert in active_alerts(row.user, now):
            if -alert.pk in row.delivered:
                continue
            kind = alert.care_key.split(':')[0]
            if not send(row, {'care': kind, 'id': alert.pk}, min(300, max(1, int((alert.valid_until-now).total_seconds())))):
                if row.pk:
                    row.save(update_fields=['delivered'])
                return bool(row.pk)
            row.delivered = (row.delivered + [-alert.pk])[-500:]
        row.last_tick = now
        row.save(update_fields=['last_tick', 'delivered'])


@csrf_exempt
@require_POST
def tick(request):
    token = request.headers.get('Authorization', '').removeprefix('Bearer ')
    try:
        header = jwt.get_unverified_header(token)
        if header['alg'] != 'RS256':
            return HttpResponse(status=403)
        claims = jwt.decode(token, keys.get_signing_key_from_jwt(token).key, algorithms=['RS256'],
                            issuer=issuer, audience='medigurdian-reminders', options={'require': ['exp','iat']})
        if (claims['repository'] != repo or claims['ref'] != 'refs/heads/main'
                or claims['workflow_ref'] != repo + '/.github/workflows/reminders.yml@refs/heads/main'
                or claims['event_name'] not in ('schedule', 'workflow_dispatch', 'push')):
            return HttpResponse(status=403)
    except (jwt.PyJWTError, KeyError, ValueError):
        return HttpResponse(status=403)
    return HttpResponse(status=503 if check_devices() else 204)


def check_devices():
    from .services.smart import scan
    failed = False
    try:
        scan()
    except Exception:
        log.exception("Smart reminder scan failed")
        failed = True
    for pk in PushDevice.objects.values_list('pk', flat=True):
        try:
            if dispatch(pk):
                failed = True
        except Exception as exc:
            log.warning('Reminder dispatch failed %s', type(exc).__name__)
            failed = True
    return failed


last_success = None


def clock_health(request):
    """Expose only liveness, never subscription data or an unauthenticated send action."""
    fresh = last_success and timezone.now() - last_success < timedelta(seconds=95)
    return HttpResponse(status=204 if fresh else 503, headers={'Cache-Control': 'no-store'})


def check_while_awake():
    """Independent of open tabs. No keep-alive traffic or external polling."""
    import time
    from django.db import connections
    global last_success
    first = True
    while True:
        try:
            failed = check_devices()
            if not failed:
                last_success = timezone.now()
            if first and not failed:
                log.info("Background reminder check completed")
                first = False
        except Exception as exc:
            log.warning("Background check unavailable %s", type(exc).__name__)
        finally:
            connections.close_all()
        time.sleep(max(0.25, 60.2 - time.time() % 60))


def manifest(request):
    return JsonResponse({
        "id": "/", "name": constants.BRAND_NAME, "short_name": constants.BRAND_NAME,
        "start_url": "/dashboard/", "scope": "/", "display": "standalone",
        "background_color": "#F8F9FD", "theme_color": "#7765B5",
        "icons": [{"src": f"/app-icon/{s}.png?v=9", "sizes": f"{s}x{s}", "type": "image/png"}
                  for s in (192, 512)],
    }, content_type="application/manifest+json", headers={"Cache-Control": "no-cache"})


def icon(request, size):
    from PIL import Image, ImageDraw
    if size not in (192, 512):
        return HttpResponse(status=404)
    image = Image.new("RGB", (1024, 1024), "#7765B5")
    ImageDraw.Draw(image).line([(135,520),(339,520),(433,241),(597,783),(692,520),(889,520)],
                               fill="white", width=67, joint="curve")
    response = HttpResponse(content_type="image/png")
    image.resize((size, size), Image.Resampling.LANCZOS).save(response, "PNG")
    response['Cache-Control'] = 'public, max-age=86400'
    return response


def ticket_data(row, dose):
    med = dose.medicine
    version = salted_hmac('dose-details', json.dumps([
        med.pk, med.name, med.dosage_display, str(dose.date),
        str(dose.scheduled_time), dose.updated_at.isoformat()
    ])).hexdigest()
    return [row.pk, row.user_id, dose.pk, version]


def resolve_ticket(request, lock=False):
    if not request.user.is_authenticated or len(request.body) > 1024:
        return None
    try:
        data = signing.loads(request.body.decode(), salt='dose-push-v1', max_age=3600)
        device_id, owner, dose_id, _ = data
    except (signing.BadSignature, ValueError, TypeError):
        return None
    if owner != request.user.pk:
        return None
    devices = PushDevice.objects.filter(user_id=owner, pk=device_id, show_details=True)
    logs = MedicineDoseLog.objects.select_related('medicine').filter(
        pk=dose_id, user_id=owner, medicine__user_id=owner,
        status=constants.DoseStatus.PENDING.value, medicine__is_reminder_enabled=True,
        medicine__status=constants.MedicineStatus.ACTIVE.value)
    if lock:
        devices = devices.select_for_update()
        logs = logs.select_for_update()
    row = devices.first()
    dose = logs.first()
    if not row or not dose or ticket_data(row, dose) != data or not dose.medicine.occurs_on(dose.date):
        return None
    return dose


@csrf_exempt
@require_POST
def push_preview(request):
    # Read only. Require the signed push ticket and the owner's current login.
    from django.middleware.csrf import get_token
    dose = resolve_ticket(request)
    if not dose:
        return HttpResponse(status=409)
    return JsonResponse(dict(name=dose.medicine.name, amount=dose.medicine.dosage_display,
                             time=dose.scheduled_time.strftime('%H:%M'), csrf=get_token(request)),
                        headers={'Cache-Control': 'no-store'})


@require_POST
@transaction.atomic
def push_taken(request):
    from .services import audit
    dose = resolve_ticket(request, lock=True)
    if not dose:
        return HttpResponse(status=409)
    doses.mark_dose(dose, constants.DoseStatus.TAKEN.value, actor=request.user)
    audit.log(request, 'dose_taken', target=f'dose:{dose.pk}')
    return HttpResponse(status=204)
