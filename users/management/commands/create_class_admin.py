"""Create a local-only administrator for the class project."""

from getpass import getpass

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create the local development admin account."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("This command is available only when DEBUG=True.")

        username = input("Admin username [admin]: ").strip() or "admin"
        password = getpass("Admin password: ")
        if not password:
            raise CommandError("The password cannot be blank.")
        password_again = getpass("Enter the password again: ")
        if password != password_again:
            raise CommandError("The passwords did not match.")

        user, created = User.objects.get_or_create(username=username)
        user.is_staff = True
        user.is_superuser = True
        user.set_password(password)
        user.save()

        if created:
            self.stdout.write(self.style.SUCCESS("Development admin account created."))
        else:
            self.stdout.write(
                self.style.SUCCESS("Development admin account password updated.")
            )
