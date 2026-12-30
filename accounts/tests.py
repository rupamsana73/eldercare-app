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
                 "profile_edit", "nearby_pharmacy")
        for name in pages:
            with self.subTest(page=name):
                response = self.client.get(reverse(name), secure=True)
                self.assertEqual(response.status_code, 200)

    def test_reader_is_unavailable(self):
        for suffix in ("", "process/", "add-medicines/"):
            url = "/prescription-reader/" + suffix
            with self.subTest(path=url):
                self.assertEqual(self.client.get(url, secure=True).status_code, 404)
                self.assertEqual(self.client.post(url, secure=True).status_code, 404)
        for page in ("dashboard", "manage_medicine", "add_medicine"):
            self.assertNotContains(self.client.get(reverse(page), secure=True), "prescription-reader/")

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


class LoginRedirectTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username="login_redirect_user",
            email="login-redirect@example.com",
            password="A-long-password-123!",
        )

    def login_data(self, **extra):
        return {
            "login": self.user.username,
            "password": "A-long-password-123!",
            **extra,
        }

    def test_login_form_omits_empty_next_value(self):
        response = self.client.get(reverse("account_login"))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'name="next"')
        self.assertNotContains(response, 'value="None"')

    def test_successful_login_without_next_uses_dashboard(self):
        response = self.client.post(
            reverse("account_login"),
            self.login_data(),
        )

        self.assertRedirects(
            response,
            reverse("dashboard"),
            fetch_redirect_response=False,
        )

    def test_successful_login_honors_safe_next(self):
        next_url = reverse("profile")
        response = self.client.post(
            reverse("account_login"),
            self.login_data(next=next_url),
        )

        self.assertRedirects(response, next_url, fetch_redirect_response=False)

    def test_successful_login_rejects_unsafe_next(self):
        unsafe_url = "https://example.invalid/"
        response = self.client.post(
            f"{reverse('account_login')}?next=https%3A%2F%2Fexample.invalid%2F",
            self.login_data(next=unsafe_url),
        )

        self.assertRedirects(
            response,
            reverse("dashboard"),
            fetch_redirect_response=False,
        )

    def test_invalid_login_displays_form_errors(self):
        response = self.client.post(
            reverse("account_login"),
            self.login_data(password="incorrect-password"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertContains(
            response,
            "The username and/or password you specified are not correct.",
        )

    def test_legacy_login_url_does_not_forward_unsafe_next(self):
        response = self.client.get(
            reverse("login"),
            {"next": "https://example.invalid/"},
        )

        self.assertRedirects(
            response,
            reverse("account_login"),
            fetch_redirect_response=False,
        )

    def test_legacy_login_url_forwards_safe_next(self):
        next_url = reverse("profile")
        response = self.client.get(reverse("login"), {"next": next_url})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response["Location"],
            f"{reverse('account_login')}?next=%2Fprofile%2F",
        )


class EmergencySaveTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="contact_test")
        self.client.force_login(self.user)

    def save_contact(self, name, priority=1, **extra):
        data = dict(name=name, phone="2025550100", relationship="friend", priority=priority)
        return self.client.post(reverse("save_emergency_contact"), {**data, **extra}, secure=True)

    def test_contact_order_and_first(self):
        for name in ("One", "Two"):
            self.assertEqual(self.save_contact(name).status_code, 302)
        first, second = self.user.emergency_contacts.order_by("priority")
        self.assertEqual((first.name, first.is_primary, second.is_primary), ("Two", True, False))
        self.client.post(reverse("make_primary_contact", args=[second.pk]), secure=True)
        second.refresh_from_db()
        self.assertTrue(second.is_primary)
        self.client.post(reverse("delete_emergency_contact", args=[second.pk]), secure=True)
        first.refresh_from_db()
        self.assertEqual((first.priority, first.is_primary), (1, True))

    def test_duplicate_and_invalid_edit(self):
        self.save_contact("Test")
        row = self.user.emergency_contacts.get()
        self.assertEqual(self.save_contact("Test", phone="202 555 0100").status_code, 400)
        invalid = self.save_contact("New", contact_id=row.pk, phone="12")
        self.assertContains(invalid, f'id="contactId" value="{row.pk}"', status_code=400)
        self.assertEqual(self.save_contact("New", contact_id=row.pk).status_code, 302)
        self.assertEqual(self.user.emergency_contacts.get().name, "New")
