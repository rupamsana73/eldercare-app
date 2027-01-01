from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .constants import DoseStatus, Permission
from .forms import MedicineForm
from .models import (Appointment, CareLink, HealthRecord, Medicine, MedicineDoseLog,
                     MedicineTime, Notification, PushDevice, TabletStock)
from .services import care, doses, medicines, smart


class SmartTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(username="planner")
        self.other = get_user_model().objects.create_user(username="helper")
        self.client.force_login(self.owner)
        self.now = timezone.localtime().replace(microsecond=0)
        self.due = self.now - timedelta(minutes=31)
        self.med = Medicine.objects.create(user=self.owner, name="Example", food_timing="After Food",
            start_date=self.due.date(), is_reminder_enabled=True)
        Medicine.objects.filter(pk=self.med.pk).update(created_at=self.due-timedelta(days=1))
        MedicineTime.objects.create(medicine=self.med, time=self.due.time())
        self.log, _ = MedicineDoseLog.objects.get_or_create(medicine=self.med, user=self.owner,
            scheduled_time=self.due.time(), date=self.due.date())

    def test_stock_edit_taken_undo_and_refill(self):
        form = MedicineForm(dict(name="Example", dosage_unit="mg", food_timing="After Food",
            start_date=self.due.date(), reminder_times="10:30", tablets_left="7", tablets_used="1.5",
            is_reminder_enabled="on", frequency_type="daily", dose_per_day=1), user=self.owner, instance=self.med)
        self.assertTrue(form.is_valid(), form.errors)
        med = medicines.save_medicine(form, user=self.owner)
        dose = med.dose_logs.order_by("-date").first()
        doses.mark_dose(dose, DoseStatus.TAKEN)
        doses.mark_dose(dose, DoseStatus.TAKEN)
        self.assertEqual(med.stock.remaining, 5.5)
        doses.mark_dose(dose, DoseStatus.PENDING)
        self.assertEqual(med.stock.remaining, 7)
        self.assertContains(self.client.get(reverse("manage_medicine"), secure=True), "7 tablets left")

    def test_refill_window(self):
        stock = TabletStock.objects.create(medicine=self.med, quantity=2, per_dose=1)
        smart.scan(self.now)
        smart.scan(self.now)
        self.assertEqual(Notification.objects.filter(care_key__startswith="refill:").count(), 1)
        stock.quantity = 4
        self.assertFalse(smart.refill_due(stock, self.now))
        stock.medicine.end_date = self.now.date()
        stock.quantity = 1
        self.assertFalse(smart.refill_due(stock, self.now))

    def test_family_permission_and_consent(self):
        link = CareLink.objects.create(owner=self.owner, member=self.other,
            status="accepted", accepted_at=self.due-timedelta(days=1), permissions=["view_medicines"])
        smart.scan(self.now)
        self.assertFalse(self.other.notifications.exists())
        care.update_permissions(link, [Permission.RECEIVE_ALERTS.value])
        smart.scan(self.due+timedelta(minutes=29))
        self.assertFalse(self.other.notifications.exists())
        smart.scan(self.now)
        smart.scan(self.now)
        alert = self.other.notifications.get()
        self.assertNotIn(self.med.name, alert.message)
        doses.mark_dose(self.log, DoseStatus.TAKEN)
        self.assertFalse(smart.active_alerts(self.other, self.now).exists())
        care.update_permissions(link, [])
        self.assertFalse(self.other.notifications.exists())

    def test_family_skips_confirmed(self):
        CareLink.objects.create(owner=self.owner, member=self.other, status="accepted",
            accepted_at=self.due-timedelta(days=1), permissions=["receive_alerts"])
        doses.mark_dose(self.log, DoseStatus.TAKEN)
        smart.scan(self.now)
        self.assertFalse(self.other.notifications.exists())

    def test_visits_and_android(self):
        path = reverse("planner")
        self.assertContains(self.client.get(path, secure=True), "Doctor appointments")
        data = {"doctor":"Dr Example", "starts_at":(self.now+timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
                "lead_minutes":60}
        self.assertEqual(self.client.post(path,data,secure=True).status_code,302)
        obj = Appointment.objects.get()
        self.assertFalse(any(i.get("care") for i in self.client.get(
            "/android/schedule/?actions=1",secure=True).json()["items"].values()))
        items = self.client.get("/android/schedule/?actions=1&care=1",secure=True).json()["items"]
        self.assertTrue(any(i.get("care") for i in items.values()))
        smart.scan(obj.remind_at)
        smart.scan(obj.remind_at)
        self.assertEqual(self.owner.notifications.filter(care_key__startswith="visit:").count(),1)
        self.client.force_login(self.other)
        url = reverse("cancel_visit", args=[obj.pk])
        self.assertEqual(self.client.post(url,secure=True).status_code,404)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url,secure=True).status_code,302)
        self.assertFalse(Appointment.objects.exists())

    def test_pdf(self):
        HealthRecord.objects.create(user=self.owner, metric="blood_pressure", value=120, secondary_value=80, unit="mmHg")
        url = reverse("monthly_pdf")
        self.assertEqual(self.client.get(url,{"month":"invalid"},secure=True).status_code,400)
        result = self.client.get(url,{"month":self.now.strftime("%Y-%m")},secure=True)
        self.assertTrue(result.content.startswith(b"%PDF"))
        self.assertIn("no-store",result["Cache-Control"])
        self.assertContains(self.client.get(reverse("health_overview"),secure=True),"Download PDF")

    @patch("accounts.push.send",return_value=True)
    def test_push_dedup(self, send):
        from .push import dispatch
        device = PushDevice.objects.create(user=self.other, fingerprint="sample", subscription="demo")
        smart.issue(self.other,"family:1:2",self.now+timedelta(hours=1),"Alert","Private","/notifications/")
        dispatch(device.pk)
        PushDevice.objects.update(last_tick=None)
        dispatch(device.pk)
        send.assert_called_once()
        self.assertEqual(send.call_args.args[1]["care"],"family")
