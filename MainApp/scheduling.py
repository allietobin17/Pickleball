"""Helpers for randomly pairing players and building league schedules."""

from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone

from .models import BracketGame, Game, League, PlayerProfile, Team


def create_teams(league):
    """Randomly pair league members according to the selected division."""
    players = list(league.memberships.select_related("user").order_by("?"))
    if len(players) < 4:
        raise ValueError("At least four players are needed to create doubles teams.")
    if len(players) % 2:
        raise ValueError("Doubles teams need an even number of players.")
    if league.teams.exists():
        raise ValueError("Teams have already been created for this league.")

    if league.division in [League.Division.WOMENS, League.Division.MENS]:
        required_gender = (
            PlayerProfile.Gender.WOMAN
            if league.division == League.Division.WOMENS
            else PlayerProfile.Gender.MAN
        )
        for membership in players:
            profile, _ = PlayerProfile.objects.get_or_create(user=membership.user)
            if profile.gender != required_gender:
                raise ValueError(
                    "Every player in this division must choose the matching gender "
                    "in their private profile."
                )

    if league.division == League.Division.MIXED:
        women = []
        men = []
        for membership in players:
            profile, _ = PlayerProfile.objects.get_or_create(user=membership.user)
            if profile.gender == PlayerProfile.Gender.WOMAN:
                women.append(membership)
            elif profile.gender == PlayerProfile.Gender.MAN:
                men.append(membership)
        if len(women) != len(men) or len(women) * 2 != len(players):
            raise ValueError(
                "Mixed doubles needs equal numbers of players who selected woman and man."
            )
        players = []
        for woman, man in zip(women, men):
            players.extend([woman, man])

    with transaction.atomic():
        for number in range(0, len(players), 2):
            team_number = number // 2 + 1
            team = Team.objects.create(
                league=league,
                name="Team " + str(team_number),
                seed=team_number,
            )
            team.players.add(players[number].user, players[number + 1].user)


def _round_robin(teams):
    """Return one cycle of round-robin pairings using the circle method."""
    rotating_teams = teams[:]
    if len(rotating_teams) % 2:
        rotating_teams.append(None)

    rounds = []
    for _ in range(len(rotating_teams) - 1):
        pairings = []
        for index in range(len(rotating_teams) // 2):
            team_one = rotating_teams[index]
            team_two = rotating_teams[-(index + 1)]
            if team_one is not None and team_two is not None:
                pairings.append((team_one, team_two))
        rounds.append(pairings)
        rotating_teams = [
            rotating_teams[0],
            rotating_teams[-1],
        ] + rotating_teams[1:-1]
    return rounds


def create_schedule(league):
    """Schedule each team for its requested number of games and court limits."""
    teams = list(league.teams.order_by("seed"))
    if len(teams) < 2:
        raise ValueError("Create at least two teams before making a schedule.")
    if len(teams) * league.games_per_team % 2:
        raise ValueError(
            "The number of teams times games per team must be even. "
            "Change the game target by one and try again."
        )

    if league.games.exists():
        if league.games.filter(team_one_score__isnull=False).exists() or league.games.filter(
            team_two_score__isnull=False
        ).exists():
            raise ValueError("A schedule with entered scores cannot be replaced.")
        if league.bracket_games.exists():
            raise ValueError("The schedule cannot be changed after playoff games are made.")

    rounds = _round_robin(teams)
    games_played = {team.id: 0 for team in teams}
    scheduled_rounds = []

    while min(games_played.values()) < league.games_per_team:
        found_games = False
        for round_pairings in rounds:
            pairings = []
            for team_one, team_two in round_pairings:
                if (
                    games_played[team_one.id] < league.games_per_team
                    and games_played[team_two.id] < league.games_per_team
                ):
                    pairings.append((team_one, team_two))
                    games_played[team_one.id] += 1
                    games_played[team_two.id] += 1
                    found_games = True
            if pairings:
                scheduled_rounds.append(pairings)
        if not found_games:
            raise ValueError("The requested games cannot be fairly scheduled for these teams.")

    rounds_by_week = [[] for _ in range(league.weeks)]
    for round_index, pairings in enumerate(scheduled_rounds):
        week_index = round_index * league.weeks // len(scheduled_rounds)
        rounds_by_week[week_index].append(pairings)

    if league.ends_at:
        available_seconds = (
            datetime.combine(league.starts_on, league.ends_at)
            - datetime.combine(league.starts_on, league.starts_at)
        ).total_seconds()
        if available_seconds <= 0:
            raise ValueError("The end time must be later than the start time.")
        available_hours = int(available_seconds // 3600)
        for week_rounds in rounds_by_week:
            required_hours = sum(
                (len(pairings) + league.court_count - 1) // league.court_count
                for pairings in week_rounds
            )
            if required_hours > available_hours:
                raise ValueError(
                    "The requested games will not fit between the start and end times. "
                    "Add courts, extend the time, or reduce games per team."
                )

    base_time = timezone.make_aware(datetime.combine(league.starts_on, league.starts_at))
    with transaction.atomic():
        league.games.all().delete()
        for week_index, week_rounds in enumerate(rounds_by_week):
            time_slot = 0
            week = week_index + 1
            for event_round, pairings in enumerate(week_rounds, start=1):
                for court_index in range(0, len(pairings), league.court_count):
                    court_games = pairings[court_index:court_index + league.court_count]
                    scheduled_at = base_time + timedelta(
                        days=week_index * 7,
                        hours=time_slot,
                    )
                    for court_number, (team_one, team_two) in enumerate(court_games, start=1):
                        Game.objects.create(
                            league=league,
                            week=week,
                            round_number=event_round,
                            court_number=court_number,
                            scheduled_at=scheduled_at,
                            team_one=team_one,
                            team_two=team_two,
                        )
                    time_slot += 1

        league.schedule_generated = True
        league.save(update_fields=["schedule_generated"])


def _seed_order(bracket_size):
    """Return standard seed positions for a power-of-two playoff bracket."""
    seeds = [1, 2]
    while len(seeds) < bracket_size:
        next_size = len(seeds) * 2
        expanded = []
        for seed in seeds:
            expanded.extend([seed, next_size + 1 - seed])
        seeds = expanded
    return seeds


def _advance_winner(bracket_game, winner):
    """Place a winner in its next-round bracket slot."""
    next_game = BracketGame.objects.filter(
        league=bracket_game.league,
        round_number=bracket_game.round_number + 1,
        slot=bracket_game.slot // 2,
    ).first()
    if next_game is None:
        return
    if bracket_game.slot % 2 == 0:
        next_game.team_one = winner
    else:
        next_game.team_two = winner
    next_game.save(update_fields=["team_one", "team_two"])


def create_bracket(league):
    """Seed a single-elimination bracket from league standings."""
    if not league.playoffs_enabled:
        raise ValueError("Enable playoffs in the league settings first.")
    if league.bracket_games.exists():
        raise ValueError("A playoff bracket has already been created.")
    games = list(league.games.select_related("team_one", "team_two"))
    if not games or any(not game.is_scored() for game in games):
        raise ValueError("Enter every regular-season score before creating playoffs.")

    standings = {}
    for team in league.teams.all():
        standings[team.id] = {
            "team": team,
            "wins": 0,
            "losses": 0,
            "points_for": 0,
            "points_against": 0,
        }

    for game in games:
        team_one = standings[game.team_one_id]
        team_two = standings[game.team_two_id]
        team_one["points_for"] += game.team_one_score
        team_one["points_against"] += game.team_two_score
        team_two["points_for"] += game.team_two_score
        team_two["points_against"] += game.team_one_score
        if game.team_one_score > game.team_two_score:
            team_one["wins"] += 1
            team_two["losses"] += 1
        else:
            team_two["wins"] += 1
            team_one["losses"] += 1

    ranked_teams = sorted(
        standings.values(),
        key=lambda row: (
            -row["wins"],
            row["losses"],
            -(row["points_for"] - row["points_against"]),
            -row["points_for"],
        ),
    )
    bracket_size = 1
    while bracket_size < len(ranked_teams):
        bracket_size *= 2

    teams_by_seed = {
        seed: row["team"] for seed, row in enumerate(ranked_teams, start=1)
    }
    seed_order = _seed_order(bracket_size)
    round_count = bracket_size.bit_length() - 1
    start_time = timezone.make_aware(datetime.combine(league.starts_on, league.starts_at))

    with transaction.atomic():
        league.bracket_games.all().delete()
        for round_number in range(1, round_count + 1):
            games_in_round = bracket_size // (2 ** round_number)
            for slot in range(games_in_round):
                team_one = None
                team_two = None
                if round_number == 1:
                    team_one = teams_by_seed.get(seed_order[slot * 2])
                    team_two = teams_by_seed.get(seed_order[slot * 2 + 1])
                BracketGame.objects.create(
                    league=league,
                    round_number=round_number,
                    slot=slot,
                    scheduled_at=start_time + timedelta(days=league.weeks * 7, hours=slot),
                    team_one=team_one,
                    team_two=team_two,
                )

        for round_number in range(1, round_count + 1):
            for bracket_game in league.bracket_games.filter(round_number=round_number):
                if bool(bracket_game.team_one_id) != bool(bracket_game.team_two_id):
                    _advance_winner(
                        bracket_game,
                        bracket_game.team_one or bracket_game.team_two,
                    )

        league.bracket_generated = True
        league.save(update_fields=["bracket_generated"])


def save_bracket_score(bracket_game, team_one_score, team_two_score, user):
    """Save a final playoff score and move its winner into the next round."""
    if bracket_game.is_scored():
        raise ValueError("This playoff score has already been submitted.")
    if not bracket_game.team_one_id or not bracket_game.team_two_id:
        raise ValueError("Both teams need to be assigned before entering a score.")
    if team_one_score == team_two_score:
        raise ValueError("A pickleball game cannot end in a tie.")

    bracket_game.team_one_score = team_one_score
    bracket_game.team_two_score = team_two_score
    bracket_game.score_entered_by = user
    bracket_game.score_entered_at = timezone.now()
    bracket_game.save(
        update_fields=[
            "team_one_score",
            "team_two_score",
            "score_entered_by",
            "score_entered_at",
        ]
    )
    winner = (
        bracket_game.team_one
        if team_one_score > team_two_score
        else bracket_game.team_two
    )
    _advance_winner(bracket_game, winner)
