from datetime import time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Medicine, MedicineTime


class ScheduleTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.user = users.create_user(username="v17-test")
        self.client.force_login(self.user)
        self.now = timezone.localtime().replace(hour=10, minute=15, second=0, microsecond=0)
        self.url = "/android/schedule/?actions=1&offline=1"

    def add(self, name, user=None):
        medicine = Medicine.objects.create(user=user or self.user, name=name, food_timing="After Food",
            is_reminder_enabled=True, start_date=self.now.date())
        MedicineTime.objects.create(medicine=medicine,time=time(10))
        from accounts.services.doses import refresh_medicine_doses
        refresh_medicine_doses(medicine)
        return medicine

    def test_completed_is_private_and_not_pending(self):
        with patch("django.utils.timezone.now",return_value=self.now):
            self.add("Demo")
            self.add("Other",get_user_model().objects.create_user(username="other"))
            data = self.client.get(self.url,secure=True).json()
            self.assertEqual(len(data["items"]),14)
            self.assertEqual(data["completed"],{})
            self.assertGreater(data["through"],max(data["times"]))
            self.assertContains(self.client.get(reverse("dashboard"),secure=True),'class="plan-jump"')
            key = min(data["items"],key=lambda k:data["items"][k]["at"])
            self.assertEqual(self.client.post("/android/taken/", {"key":key},secure=True).status_code,204)
            new = self.client.get(self.url,secure=True).json()
            self.assertNotIn(key,new["items"])
            self.assertEqual(list(new["completed"]),[key])
            self.assertEqual(new["completed"][key]["saved"],int(self.now.timestamp()*1000))
            self.assertNotIn("completed",self.client.get("/android/schedule/?actions=1",secure=True).json())
            self.assertNotContains(self.client.get(reverse("dashboard"),secure=True),'class="plan-jump"')

    def test_schedule_query_count(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        self.add("First")
        with CaptureQueriesContext(connection) as one:
            self.client.get(self.url,secure=True)
        for i in range(6):
            self.add(f"Extra {i}")
        with CaptureQueriesContext(connection) as many:
            self.client.get(self.url,secure=True)
        self.assertLessEqual(len(many),len(one))

