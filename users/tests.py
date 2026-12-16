from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from MainApp.models import PlayerProfile


class RegistrationTests(TestCase):
    def test_registration_creates_standard_user_who_can_log_in(self):
        response = self.client.post(
            reverse("users:register"),
            {
                "username": "newplayer",
                "email": "newplayer@example.com",
                "gender": PlayerProfile.Gender.WOMAN,
                "password1": "a-strong-password-123",
                "password2": "a-strong-password-123",
                "is_staff": "on",
                "is_superuser": "on",
            },
        )

        self.assertEqual(response.status_code, 302)
        player = User.objects.get(username="newplayer")
        self.assertFalse(player.is_staff)
        self.assertFalse(player.is_superuser)

        self.client.post(reverse("users:logout"))
        login_response = self.client.post(
            reverse("users:login"),
            {"username": "newplayer", "password": "a-strong-password-123"},
        )

        self.assertEqual(login_response.status_code, 302)
        self.assertEqual(
            self.client.get(reverse("MainApp:dashboard")).status_code,
            200,
        )
