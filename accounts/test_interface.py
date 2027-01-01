from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .interface import CATALOG
from .models import Medicine


class DisplayTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="display_demo", first_name="Edit")
        self.client.force_login(user)
        Medicine.objects.create(user=user, name="Health", food_timing="After Food")

    def test_switch(self):
        for code in ("bn", "hi", "en", "hi", "invalid"):
            self.client.cookies["mg_lang"] = code
            response = self.client.get(reverse("manage_medicine"), secure=True)
            lang = code if code != "invalid" else "en"
            self.assertEqual(response.headers["Content-Language"], lang)
            self.assertContains(response, f'<html lang="{lang}">')
            self.assertContains(response, "Health")
            self.assertContains(response, {"bn": "ড্যাশবোর্ড", "hi": "डैशबोर्ड", "en": "Dashboard"}[lang])

    def test_pages(self):
        for code in ("bn", "hi"):
            self.client.cookies["mg_lang"] = code
            for name in ("dashboard", "add_medicine", "reminder", "emergency", "quick_call",
                         "health_overview", "care_circle", "care_hub", "notification_list",
                         "assistant", "profile", "profile_edit", "nearby_pharmacy"):
                with self.subTest(page=name, lang=code):
                    response = self.client.get(reverse(name), secure=True)
                    self.assertContains(response, CATALOG["Display & language"][int(code == "hi")])
                    if name == "add_medicine":
                        self.assertContains(response, 'value="After Food"')

    def test_guest(self):
        self.client.logout()
        self.client.cookies["mg_lang"] = "bn"
        self.assertContains(self.client.get("/accounts/login/", secure=True), 'data-display-open')
