from datetime import time, timedelta
from hashlib import sha256

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.utils import timezone

from .models import Medicine, MedicineTime, MedicineDoseLog
from .constants import DoseStatus


class AndroidTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='demo')
        self.client.force_login(self.user)

    def test_proof_expiry_replay_and_csrf(self):
        proof = 'a' * 64
        url = '/android/sign-in/' + sha256(proof.encode()).hexdigest() + '/'
        self.assertIn('/accounts/google/login/', Client().get(url, secure=True).url)
        code = self.client.get(url, secure=True).context['code']
        form = dict(code=code, verifier=proof)
        endpoint = '/android/exchange/'
        self.assertEqual(Client(enforce_csrf_checks=True).post(endpoint, form, secure=True).status_code, 403)
        phone = Client()
        phone.post(endpoint, dict(form, verifier='b'*64), secure=True)
        self.assertNotIn('_auth_user_id', phone.session)
        phone.post(endpoint, form, secure=True)
        self.assertEqual(phone.session['_auth_user_id'], str(self.user.pk))
        other = Client()
        other.post(endpoint, form, secure=True)
        self.assertNotIn('_auth_user_id', other.session)
        from django.contrib.sessions.models import Session
        code = self.client.get(url, secure=True).context['code']
        Session.objects.filter(pk=code).update(expire_date=timezone.now()-timedelta(seconds=1))
        other.post(endpoint, dict(form, code=code), secure=True)
        self.assertNotIn('_auth_user_id', other.session)

    def test_private_schedule_and_taken(self):
        url = '/android/schedule/'
        self.assertEqual(Client().get(url, secure=True).status_code, 401)
        day = timezone.localdate()+timedelta(days=1)
        def add(user):
            med = Medicine.objects.create(user=user, name='demo', start_date=day, end_date=day,
                                         food_timing='After Food', is_reminder_enabled=True)
            MedicineTime.objects.create(medicine=med, time=time(11))
            return med
        add(get_user_model().objects.create_user(username='other'))
        self.assertEqual(self.client.get(url, secure=True).json()['times'], [])
        med = add(self.user)
        self.assertEqual(len(self.client.get(url, secure=True).json()['times']), 1)
        MedicineDoseLog.objects.update_or_create(user=self.user, medicine=med, date=day,
            scheduled_time=time(11), defaults={'status': DoseStatus.TAKEN.value})
        self.assertEqual(self.client.get(url, secure=True).json()['times'], [])
