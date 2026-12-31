from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone


class LoginLifetimeTests(TestCase):
    def test_return_visit_and_logout(self):
        user = get_user_model().objects.create_user(username="returning", password="Test-only-345!")
        response = self.client.post(reverse("account_login"), {
            "login": user.username, "password": "Test-only-345!",
        }, secure=True)
        cookie = settings.SESSION_COOKIE_NAME
        self.assertEqual(response.cookies[cookie]["max-age"], 30 * 86400)
        key = self.client.cookies[cookie].value
        self.client.get(reverse("profile"), secure=True)
        tomorrow = timezone.now() + timedelta(days=1, minutes=5)
        with patch("django.utils.timezone.now", return_value=tomorrow):
            visit = self.client.get(reverse("profile"), secure=True)
            self.assertEqual(visit.status_code, 200)
            self.assertEqual(Session.objects.get(pk=key).expire_date, tomorrow + timedelta(days=30))
            self.client.post(reverse("logout"), secure=True)
            self.assertFalse(Session.objects.filter(pk=key).exists())
            self.client.cookies[cookie] = key
            self.assertEqual(self.client.get(reverse("profile"), secure=True).status_code, 302)
