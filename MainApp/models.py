"""Models for pickleball leagues, teams, games, and tournament brackets."""

import secrets
import string

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


def make_code():
    """Make a short code that is easier to read out loud."""
    characters = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(characters) for _ in range(7))


class PlayerProfile(models.Model):
    """Keep the information needed to build doubles teams private."""

    class Gender(models.TextChoices):
        WOMAN = "woman", "Woman"
        MAN = "man", "Man"
        OTHER = "other", "Another identity"
        PRIVATE = "private", "Prefer not to say"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="player_profile",
    )
    gender = models.CharField(
        max_length=10,
        choices=Gender.choices,
        default=Gender.PRIVATE,
    )

    def __str__(self):
        return self.user.username


class League(models.Model):
    """A private league or tournament with its own player join code."""

    class Skill(models.TextChoices):
        BEGINNER = "beginner", "Beginner"
        INTERMEDIATE = "intermediate", "Intermediate"
        ADVANCED = "advanced", "Advanced"

    class Division(models.TextChoices):
        WOMENS = "womens", "Women's"
        MENS = "mens", "Men's"
        MIXED = "mixed", "Mixed"
        SCRAMBLED = "scrambled", "Scrambled play"

    class EventType(models.TextChoices):
        LEAGUE = "league", "League"
        TOURNAMENT = "tournament", "Tournament"

    name = models.CharField(max_length=100)
    organizer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="organized_leagues",
    )
    co_admins = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="coadmin_leagues",
    )
    skill = models.CharField(max_length=15, choices=Skill.choices)
    division = models.CharField(max_length=15, choices=Division.choices)
    event_type = models.CharField(
        max_length=12,
        choices=EventType.choices,
        default=EventType.LEAGUE,
    )
    starts_on = models.DateField()
    starts_at = models.TimeField()
    ends_at = models.TimeField(blank=True, null=True)
    weeks = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(16)],
    )
    court_count = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(8)],
    )
    games_per_team = models.PositiveIntegerField(
        default=3,
        validators=[MinValueValidator(1)],
        help_text="Target number of games per team for the entire event.",
    )
    join_code = models.CharField(max_length=12, unique=True, default=make_code, editable=False)
    spectator_code = models.CharField(
        max_length=12,
        unique=True,
        default=make_code,
        editable=False,
    )
    scores_locked = models.BooleanField(default=False)
    score_deadline = models.DateTimeField(blank=True, null=True)
    schedule_generated = models.BooleanField(default=False)
    playoffs_enabled = models.BooleanField(default=False)
    bracket_generated = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["starts_on", "starts_at", "name"]

    def __str__(self):
        return self.name

    def can_submit_scores(self):
        if self.scores_locked:
            return False
        if self.score_deadline and timezone.now() >= self.score_deadline:
            return False
        return True

    def is_staff(self, user):
        if not user.is_authenticated:
            return False
        if user == self.organizer:
            return True
        return self.co_admins.filter(id=user.id).exists()

    def has_member(self, user):
        if not user.is_authenticated:
            return False
        return self.memberships.filter(user=user).exists()


class Membership(models.Model):
    """Connect a player to a league they joined."""

    league = models.ForeignKey(
        League,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["league", "user"],
                name="one_membership_per_player_per_league",
            )
        ]

    def __str__(self):
        return self.user.username + " - " + self.league.name


class Team(models.Model):
    """A doubles team created by the league organizer."""

    league = models.ForeignKey(League, on_delete=models.CASCADE, related_name="teams")
    name = models.CharField(max_length=40)
    players = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="pickleball_teams",
    )
    seed = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["seed"]
        constraints = [
            models.UniqueConstraint(
                fields=["league", "name"],
                name="one_team_name_per_league",
            ),
            models.UniqueConstraint(
                fields=["league", "seed"],
                name="one_team_seed_per_league",
            ),
        ]

    def __str__(self):
        return self.name


class Game(models.Model):
    """One scheduled match in a league."""

    league = models.ForeignKey(League, on_delete=models.CASCADE, related_name="games")
    week = models.PositiveSmallIntegerField()
    round_number = models.PositiveIntegerField()
    court_number = models.PositiveSmallIntegerField()
    scheduled_at = models.DateTimeField()
    team_one = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="home_games")
    team_two = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="away_games")
    team_one_score = models.PositiveSmallIntegerField(blank=True, null=True)
    team_two_score = models.PositiveSmallIntegerField(blank=True, null=True)
    score_entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    score_entered_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ["week", "round_number", "court_number"]

    def __str__(self):
        return self.team_one.name + " vs " + self.team_two.name

    def is_scored(self):
        return self.team_one_score is not None and self.team_two_score is not None


class BracketGame(models.Model):
    """One game slot in a single-elimination playoff bracket."""

    league = models.ForeignKey(
        League,
        on_delete=models.CASCADE,
        related_name="bracket_games",
    )
    round_number = models.PositiveSmallIntegerField()
    slot = models.PositiveSmallIntegerField()
    scheduled_at = models.DateTimeField()
    team_one = models.ForeignKey(
        Team,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="bracket_home_games",
    )
    team_two = models.ForeignKey(
        Team,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="bracket_away_games",
    )
    team_one_score = models.PositiveSmallIntegerField(blank=True, null=True)
    team_two_score = models.PositiveSmallIntegerField(blank=True, null=True)
    score_entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    score_entered_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ["round_number", "slot"]
        constraints = [
            models.UniqueConstraint(
                fields=["league", "round_number", "slot"],
                name="one_bracket_slot_per_round",
            )
        ]

    def is_scored(self):
        return self.team_one_score is not None and self.team_two_score is not None
