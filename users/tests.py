from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings


class ClassAdminCommandTests(TestCase):
    @override_settings(DEBUG=True)
    @patch(
        "users.management.commands.create_class_admin.getpass",
        side_effect=["mypassword", "mypassword"],
    )
    @patch("builtins.input", return_value="admin")
    def test_creates_requested_local_admin_credentials(self, _input_mock, _getpass_mock):
        call_command("create_class_admin", stdout=StringIO())

        admin = User.objects.get(username="admin")
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.check_password("mypassword"))

    @override_settings(DEBUG=False)
    def test_refuses_to_create_weak_admin_outside_debug(self):
        with self.assertRaises(CommandError):
            call_command("create_class_admin", stdout=StringIO())
