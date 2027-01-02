from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, TestCase

from .models import CareLink
from .permissions import can_view, get_accessible_owners, resolve_owner


class PrivacyTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner18")
        self.viewer = User.objects.create_user("viewer18", is_superuser=True)
        self.client.force_login(self.viewer)

    def test_private_pages(self):
        for url in ("/notifications/", "/api/notifications/", "/reminder/"):
            response = self.client.get(url, secure=True)
            self.assertEqual(response.status_code, 200)
            for directive in ("private", "no-store", "no-cache"):
                self.assertIn(directive, response["Cache-Control"])

    def test_login_is_not_cached(self):
        self.client.logout()
        response = self.client.get("/accounts/login/", secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])

    def test_explicit_consent(self):
        self.assertFalse(can_view(self.viewer, self.owner, "view_health"))
        link = CareLink.objects.create(owner=self.owner, member=self.viewer,
            permissions=["view_emergency"], status="accepted")
        request = RequestFactory().get("/", {"owner": self.owner.pk})
        request.user = self.viewer
        self.assertEqual(resolve_owner(request), self.owner)
        self.assertTrue(can_view(self.viewer, self.owner, "view_emergency"))
        self.assertFalse(can_view(self.viewer, self.owner, "view_health"))
        self.owner.is_active = False
        self.owner.save()
        self.assertEqual(get_accessible_owners(self.viewer), [self.viewer])
        with self.assertRaises(PermissionDenied):
            resolve_owner(request)
        self.owner.is_active = True
        self.owner.save()
        link.delete()
        with self.assertRaises(PermissionDenied):
            resolve_owner(request)

    def test_invalid_profile_does_not_switch_to_self(self):
        for raw in ("999999999999999999999999", "invalid", [self.viewer.pk, self.owner.pk]):
            response = self.client.get("/reminder/", {"owner": raw}, secure=True)
            self.assertEqual(response.status_code, 403)
            self.assertIn("no-store", response["Cache-Control"])

    def test_medicine_audit_minimizes_data(self):
        from django.urls import reverse
        from django.utils import timezone
        from .models import AuditLog, Medicine
        data = dict(name="Private sample", dosage_unit="mg", food_timing="After Food",
                    start_date=timezone.localdate(), reminder_times="10:30",
                    is_reminder_enabled="on", frequency_type="daily", dose_per_day=1)
        self.client.force_login(self.owner)
        self.client.post(reverse("add_medicine_submit"), data, secure=True)
        medicine = Medicine.objects.get()
        pk = medicine.pk
        self.client.force_login(self.viewer)
        url = reverse("delete_medicine", args=[pk])
        self.assertEqual(self.client.post(url, secure=True).status_code, 403)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url, secure=True).status_code, 302)
        entries = AuditLog.objects.filter(action__in=["medicine_created", "medicine_deleted"])
        self.assertEqual(entries.count(), 2)
        for entry in entries:
            self.assertEqual(entry.target, f"medicine:{pk}")
            self.assertEqual(entry.detail, "")
