from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from .android import dose_key
from .constants import DoseStatus
from .models import Medicine, MedicineTime, MedicineDoseLog
from .services.doses import mark_overdue_doses


class OfflineTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username='offline')
        self.client.force_login(user)
        self.at = timezone.localtime().replace(hour=8, minute=0, second=0, microsecond=0)
        self.med = Medicine.objects.create(user=user, name="Example", start_date=self.at.date(),
                                           is_reminder_enabled=True, food_timing="After Food")
        MedicineTime.objects.create(medicine=self.med, time=self.at.time())
        self.key = dose_key(self.med, int(self.at.timestamp()*1000))
        self.saved = self.at + timedelta(minutes=20)

    def submit(self, at):
        with patch("django.utils.timezone.now", return_value=self.at + timedelta(hours=9)):
            return self.client.post('/android/taken/', {"key":self.key,
                "taken_ms":int(at.timestamp()*1000)}, secure=True).status_code

    def test_late_upload_and_replay(self):
        self.assertEqual(self.submit(self.saved), 204)
        self.assertEqual(self.submit(self.saved + timedelta(minutes=2)), 204)
        self.assertEqual(MedicineDoseLog.objects.get().actual_taken_time, self.saved)

    def test_invalid(self):
        for delta in (-1, 240, 600):
            self.assertEqual(self.submit(self.at+timedelta(minutes=delta)),409)
        self.med.name="Changed"
        self.med.save()
        self.assertEqual(self.submit(self.saved),409)
        self.assertFalse(MedicineDoseLog.objects.filter(status=DoseStatus.TAKEN.value).exists())

    def test_skipped(self):
        MedicineDoseLog.objects.update_or_create(user=self.med.user,medicine=self.med,date=self.at.date(),
            scheduled_time=self.at.time(),defaults={'status':DoseStatus.SKIPPED.value})
        self.assertEqual(self.submit(self.saved),409)

    def test_delayed_after_sweep(self):
        MedicineDoseLog.objects.update_or_create(user=self.med.user,medicine=self.med,date=self.at.date(),
            scheduled_time=self.at.time(),defaults={'status':DoseStatus.PENDING.value})
        with patch("django.utils.timezone.now",return_value=self.at+timedelta(hours=7)):
            self.assertEqual(mark_overdue_doses(),1)
        self.assertEqual(self.submit(self.saved),204)
        self.assertEqual(MedicineDoseLog.objects.get().actual_taken_time,self.saved)

