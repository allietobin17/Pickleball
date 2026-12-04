from django.contrib.auth import login
from django.shortcuts import redirect, render

from .forms import RegistrationForm


def register(request):
    """Register a new player and log them in."""
    if request.method != "POST":
        form = RegistrationForm()
    else:
        form = RegistrationForm(data=request.POST)
        if form.is_valid():
            new_user = form.save()
            login(request, new_user)
            return redirect("MainApp:dashboard")

    return render(request, "registration/register.html", {"form": form})
