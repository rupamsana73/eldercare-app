from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class PageSmokeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username="smoke_user", email="smoke@example.com", password="A-long-password-123!"
        )

    def setUp(self):
        self.client.force_login(self.user)

    def test_authenticated_pages_render(self):
        pages = ("dashboard", "manage_medicine", "add_medicine", "reminder",
                 "emergency", "quick_call", "health_overview", "care_circle",
                 "care_hub", "notification_list", "assistant", "profile",
                 "profile_edit", "prescription_reader", "nearby_pharmacy")
        for name in pages:
            with self.subTest(page=name):
                response = self.client.get(reverse(name), secure=True)
                self.assertEqual(response.status_code, 200)

    def test_unprivileged_user_cannot_choose_admin_role(self):
        self.client.post(reverse("onboarding"), {"role": "admin"}, secure=True)
        self.user.profile.refresh_from_db()
        self.assertNotEqual(self.user.profile.role, "admin")

    def test_anonymous_user_cannot_access_health_records(self):
        self.client.logout()
        response = self.client.get(reverse("health_overview"), secure=True)
        self.assertEqual(response.status_code, 302)

    def test_state_change_rejects_get(self):
        for name in ("sos_start", "add_health_record", "care_invite"):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name), secure=True).status_code, 405)
