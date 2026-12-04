from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from MainApp.models import PlayerProfile


class RegistrationForm(UserCreationForm):
    """Add a private doubles preference to Django's registration form."""

    email = forms.EmailField(required=True)
    gender = forms.ChoiceField(
        choices=PlayerProfile.Gender.choices,
        label="Gender (kept private)",
    )

    class Meta:
        model = User
        fields = ["username", "email", "gender", "password1", "password2"]

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            PlayerProfile.objects.create(
                user=user,
                gender=self.cleaned_data["gender"],
            )
        return user
