"""Forms for creating pickleball leagues and entering game results."""

from django import forms

from .models import Game, League


class LeagueForm(forms.ModelForm):
    """Let an organizer choose the league format and schedule limits."""

    class Meta:
        model = League
        fields = [
            "name",
            "skill",
            "division",
            "event_type",
            "starts_on",
            "starts_at",
            "ends_at",
            "weeks",
            "court_count",
            "games_per_team",
            "score_deadline",
            "playoffs_enabled",
        ]
        widgets = {
            "starts_on": forms.DateInput(attrs={"type": "date"}),
            "starts_at": forms.TimeInput(attrs={"type": "time"}),
            "ends_at": forms.TimeInput(attrs={"type": "time"}),
            "score_deadline": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }

    def clean(self):
        cleaned_data = super().clean()
        starts_at = cleaned_data.get("starts_at")
        ends_at = cleaned_data.get("ends_at")
        if starts_at and ends_at and ends_at <= starts_at:
            self.add_error("ends_at", "The end time must be later than the start time.")
        return cleaned_data

    def clean_court_count(self):
        court_count = self.cleaned_data["court_count"]
        if court_count > 8:
            raise forms.ValidationError("An event can use up to 8 courts.")
        return court_count

    def clean_weeks(self):
        weeks = self.cleaned_data["weeks"]
        if weeks > 16:
            raise forms.ValidationError("A league can be scheduled for up to 16 weeks.")
        return weeks


class JoinLeagueForm(forms.Form):
    """Accept the private code shared by a league organizer."""

    code = forms.CharField(max_length=12, label="League code")

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()


class UsernameForm(forms.Form):
    """Look up an existing account to add as a player or co-admin."""

    username = forms.CharField(max_length=150)


class GameScoreForm(forms.ModelForm):
    """Allow a player to submit one final score."""

    class Meta:
        model = Game
        fields = ["team_one_score", "team_two_score"]
        labels = {
            "team_one_score": "Team 1 score",
            "team_two_score": "Team 2 score",
        }
        widgets = {
            "team_one_score": forms.NumberInput(attrs={"min": 0}),
            "team_two_score": forms.NumberInput(attrs={"min": 0}),
        }

    def clean(self):
        cleaned_data = super().clean()
        team_one_score = cleaned_data.get("team_one_score")
        team_two_score = cleaned_data.get("team_two_score")
        if (
            team_one_score is not None
            and team_two_score is not None
            and team_one_score == team_two_score
        ):
            raise forms.ValidationError("A pickleball game cannot end in a tie.")
        return cleaned_data
