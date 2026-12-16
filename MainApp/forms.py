"""Forms for creating pickleball leagues and entering game results."""

from django import forms
from django.contrib.auth.models import User

from .models import Game, League, Membership, PlayerProfile, Team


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


class ManualTeamForm(forms.Form):
    """Choose two unassigned league members for a doubles team."""

    player_one = forms.ModelChoiceField(
        queryset=User.objects.none(),
        label="First player",
    )
    player_two = forms.ModelChoiceField(
        queryset=User.objects.none(),
        label="Second player",
    )

    def __init__(self, league, *args, **kwargs):
        super().__init__(*args, **kwargs)
        member_ids = Membership.objects.filter(league=league).values_list(
            "user_id",
            flat=True,
        )
        assigned_player_ids = Team.objects.filter(
            league=league,
            players__isnull=False,
        ).values_list("players__id", flat=True)
        self.available_players = (
            User.objects.filter(id__in=member_ids)
            .exclude(id__in=assigned_player_ids)
            .order_by("username")
        )
        self.fields["player_one"].queryset = self.available_players
        self.fields["player_two"].queryset = self.available_players
        self.league = league

    def clean(self):
        cleaned_data = super().clean()
        player_one = cleaned_data.get("player_one")
        player_two = cleaned_data.get("player_two")
        if not player_one or not player_two:
            return cleaned_data
        if player_one == player_two:
            self.add_error("player_two", "Choose two different players.")
            return cleaned_data

        genders = dict(
            PlayerProfile.objects.filter(
                user_id__in=[player_one.id, player_two.id]
            ).values_list("user_id", "gender")
        )
        gender_one = genders.get(player_one.id, PlayerProfile.Gender.PRIVATE)
        gender_two = genders.get(player_two.id, PlayerProfile.Gender.PRIVATE)

        if self.league.division == League.Division.WOMENS:
            if any(
                gender != PlayerProfile.Gender.WOMAN
                for gender in [gender_one, gender_two]
            ):
                self.add_error(
                    None,
                    "Both players must match the gender required for this division.",
                )
        elif self.league.division == League.Division.MENS:
            if any(
                gender != PlayerProfile.Gender.MAN
                for gender in [gender_one, gender_two]
            ):
                self.add_error(
                    None,
                    "Both players must match the gender required for this division.",
                )
        elif self.league.division == League.Division.MIXED:
            if {gender_one, gender_two} != {
                PlayerProfile.Gender.WOMAN,
                PlayerProfile.Gender.MAN,
            }:
                self.add_error(
                    None,
                    "Mixed doubles teams must pair one woman and one man.",
                )
        return cleaned_data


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
