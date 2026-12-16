"""Views for pickleball leagues, games, and standings."""

import io
from collections import defaultdict

import qrcode
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Max
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import GameScoreForm, JoinLeagueForm, LeagueForm, ManualTeamForm, UsernameForm
from .models import BracketGame, Game, League, Membership, Team
from .scheduling import create_bracket, create_schedule, create_teams, save_bracket_score


def index(request):
    """Display the public home page."""
    if request.user.is_authenticated:
        return redirect("MainApp:dashboard")
    return render(request, "MainApp/index.html")


@login_required
def dashboard(request):
    """List only leagues the signed-in user belongs to or manages."""
    leagues = League.objects.filter(memberships__user=request.user).distinct()
    staff_leagues = League.objects.filter(organizer=request.user) | League.objects.filter(
        co_admins=request.user
    )
    return render(
        request,
        "MainApp/dashboard.html",
        {
            "leagues": leagues,
            "staff_leagues": staff_leagues.distinct(),
        },
    )


@login_required
def new_league(request):
    """Create a league owned by the signed-in site administrator."""
    if not request.user.is_superuser:
        return render(
            request,
            "MainApp/forbidden.html",
            status=403,
        )

    if request.method != "POST":
        form = LeagueForm()
    else:
        form = LeagueForm(data=request.POST)
        if form.is_valid():
            league = form.save(commit=False)
            league.organizer = request.user
            league.save()
            messages.success(request, "Your league is ready. Share its join code with players.")
            return redirect("MainApp:league", league_id=league.id)
    return render(request, "MainApp/new_league.html", {"form": form})


@login_required
def join_league(request):
    """Join a league using the private code supplied by its organizer."""
    if request.method != "POST":
        form = JoinLeagueForm()
    else:
        form = JoinLeagueForm(data=request.POST)
        if form.is_valid():
            try:
                league = League.objects.get(join_code=form.cleaned_data["code"])
            except League.DoesNotExist:
                form.add_error("code", "That league code was not found.")
            else:
                Membership.objects.get_or_create(league=league, user=request.user)
                messages.success(request, "You joined " + league.name + ".")
                return redirect("MainApp:league", league_id=league.id)
    return render(request, "MainApp/join_league.html", {"form": form})


@login_required
def join_by_code(request, code):
    """Join directly from the QR code printed for a league."""
    try:
        league = League.objects.get(join_code=code.upper())
    except League.DoesNotExist:
        raise Http404
    Membership.objects.get_or_create(league=league, user=request.user)
    messages.success(request, "You joined " + league.name + ".")
    return redirect("MainApp:league", league_id=league.id)


def _get_league_for_user(request, league_id):
    """Return a league only when the user joined it or has admin rights."""
    league = get_object_or_404(League, id=league_id)
    if not league.is_staff(request.user) and not league.has_member(request.user):
        raise Http404
    return league


def _make_standings(league):
    """Calculate wins, losses, and points for each team."""
    stats = defaultdict(
        lambda: {
            "wins": 0,
            "losses": 0,
            "points_for": 0,
            "points_against": 0,
        }
    )
    for game in league.games.select_related("team_one", "team_two"):
        if not game.is_scored():
            continue
        team_one = stats[game.team_one_id]
        team_two = stats[game.team_two_id]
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

    standings = []
    for team in league.teams.all():
        team_stats = stats[team.id]
        team_stats["differential"] = (
            team_stats["points_for"] - team_stats["points_against"]
        )
        standings.append({"team": team, **team_stats})
    standings.sort(
        key=lambda row: (
            -row["wins"],
            row["losses"],
            -row["differential"],
            -row["points_for"],
        )
    )
    return standings


@login_required
def league(request, league_id):
    """Show league information to its members and staff."""
    current_league = _get_league_for_user(request, league_id)
    is_staff = current_league.is_staff(request.user)
    games = current_league.games.select_related("team_one", "team_two")
    bracket_games = current_league.bracket_games.select_related("team_one", "team_two")
    memberships = current_league.memberships.select_related("user")
    team_changes_locked = (
        current_league.schedule_generated
        or current_league.games.exists()
        or current_league.bracket_games.exists()
    )
    teams = (
        current_league.teams.prefetch_related("players").order_by("seed")
        if is_staff
        else []
    )
    manual_team_form = ManualTeamForm(current_league) if is_staff else None
    return render(
        request,
        "MainApp/league.html",
        {
            "league": current_league,
            "is_staff": is_staff,
            "games": games,
            "bracket_games": bracket_games,
            "standings": _make_standings(current_league),
            "memberships": memberships if is_staff else [],
            "teams": teams,
            "manual_team_form": manual_team_form,
            "team_changes_locked": team_changes_locked,
            "can_create_manual_team": (
                manual_team_form.available_players.count() >= 2
                and not team_changes_locked
                if manual_team_form
                else False
            ),
            "score_open": current_league.can_submit_scores(),
        },
    )


@login_required
@require_POST
def make_teams(request, league_id):
    """Randomly pair the league's registered members into teams."""
    current_league = get_object_or_404(League, id=league_id)
    if not current_league.is_staff(request.user):
        raise Http404
    try:
        create_teams(current_league)
    except ValueError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "Players have been randomly paired into teams.")
    return redirect("MainApp:league", league_id=league_id)


@login_required
@require_POST
def make_manual_team(request, league_id):
    """Create one doubles team from two selected, unassigned league members."""
    current_league = get_object_or_404(League, id=league_id)
    if not current_league.is_staff(request.user):
        raise Http404
    if (
        current_league.schedule_generated
        or current_league.games.exists()
        or current_league.bracket_games.exists()
    ):
        messages.error(request, "Teams cannot be changed after the schedule is created.")
        return redirect("MainApp:league", league_id=league_id)

    form = ManualTeamForm(current_league, data=request.POST)
    if not form.is_valid():
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)
        return redirect("MainApp:league", league_id=league_id)

    players = [form.cleaned_data["player_one"], form.cleaned_data["player_two"]]
    with transaction.atomic():
        locked_league = League.objects.select_for_update().get(pk=current_league.pk)
        memberships = list(
            Membership.objects.select_for_update().filter(
                league=locked_league,
                user_id__in=[player.id for player in players],
            )
        )
        if len(memberships) != 2:
            messages.error(request, "Both selected players must still be league members.")
        elif (
            locked_league.schedule_generated
            or locked_league.games.exists()
            or locked_league.bracket_games.exists()
        ):
            messages.error(request, "Teams cannot be changed after the schedule is created.")
        elif locked_league.teams.filter(players__in=players).exists():
            messages.error(request, "One or both selected players are already on a team.")
        else:
            last_seed = locked_league.teams.aggregate(max_seed=Max("seed"))["max_seed"] or 0
            team_seed = last_seed + 1
            team = Team.objects.create(
                league=locked_league,
                name="Team " + str(team_seed),
                seed=team_seed,
            )
            team.players.add(*players)
            messages.success(request, team.name + " was created with the selected players.")
    return redirect("MainApp:league", league_id=league_id)


@login_required
@require_POST
def make_schedule(request, league_id):
    """Create a round-robin schedule using the league's game and court limits."""
    current_league = get_object_or_404(League, id=league_id)
    if not current_league.is_staff(request.user):
        raise Http404
    try:
        create_schedule(current_league)
    except ValueError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "The schedule has been generated.")
    return redirect("MainApp:league", league_id=league_id)


@login_required
@require_POST
def enter_score(request, league_id, game_id):
    """Let a participating player enter a score once while scores are open."""
    current_league = _get_league_for_user(request, league_id)
    game = get_object_or_404(Game, id=game_id, league=current_league)
    if game.is_scored():
        messages.error(request, "Submitted scores are final and cannot be changed.")
        return redirect("MainApp:league", league_id=league_id)
    if not current_league.can_submit_scores():
        messages.error(request, "Score entry is locked or the score deadline has passed.")
        return redirect("MainApp:league", league_id=league_id)
    is_player = game.team_one.players.filter(id=request.user.id).exists()
    is_player = is_player or game.team_two.players.filter(id=request.user.id).exists()
    if not is_player:
        raise Http404

    form = GameScoreForm(data=request.POST, instance=game)
    if form.is_valid():
        game = form.save(commit=False)
        game.score_entered_by = request.user
        game.score_entered_at = timezone.now()
        game.save()
        messages.success(request, "Final score saved.")
    else:
        for error in form.non_field_errors():
            messages.error(request, error)
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)
    return redirect("MainApp:league", league_id=league_id)


@login_required
@require_POST
def lock_scores(request, league_id):
    """Allow league staff to lock or reopen score entry."""
    current_league = get_object_or_404(League, id=league_id)
    if not current_league.is_staff(request.user):
        raise Http404
    current_league.scores_locked = not current_league.scores_locked
    current_league.save(update_fields=["scores_locked"])
    if current_league.scores_locked:
        messages.success(request, "Score entry is locked.")
    else:
        messages.success(request, "Score entry is open again.")
    return redirect("MainApp:league", league_id=league_id)


@login_required
@require_POST
def add_player(request, league_id):
    """Add an existing Rally account to a league."""
    current_league = get_object_or_404(League, id=league_id)
    if not current_league.is_staff(request.user):
        raise Http404
    form = UsernameForm(data=request.POST)
    if form.is_valid():
        try:
            player = User.objects.get(username__iexact=form.cleaned_data["username"])
        except User.DoesNotExist:
            messages.error(request, "No account has that username.")
        else:
            Membership.objects.get_or_create(league=current_league, user=player)
            messages.success(request, player.username + " was added to the league.")
    return redirect("MainApp:league", league_id=league_id)


@login_required
@require_POST
def remove_player(request, league_id, player_id):
    """Remove a player's league membership without deleting their match history."""
    current_league = get_object_or_404(League, id=league_id)
    if not current_league.is_staff(request.user):
        raise Http404

    membership = get_object_or_404(
        Membership,
        league=current_league,
        user_id=player_id,
    )
    username = membership.user.username
    membership.delete()
    messages.success(request, username + " was removed from the league.")
    return redirect("MainApp:league", league_id=league_id)


@login_required
@require_POST
def add_co_admin(request, league_id):
    """Let the league organizer add another registered co-admin."""
    current_league = get_object_or_404(League, id=league_id)
    if not current_league.is_staff(request.user):
        raise Http404
    form = UsernameForm(data=request.POST)
    if form.is_valid():
        try:
            co_admin = User.objects.get(username__iexact=form.cleaned_data["username"])
        except User.DoesNotExist:
            messages.error(request, "No account has that username.")
        else:
            if co_admin == current_league.organizer:
                messages.error(request, "The organizer already has admin rights.")
            else:
                current_league.co_admins.add(co_admin)
                messages.success(request, co_admin.username + " is now a co-admin.")
    return redirect("MainApp:league", league_id=league_id)


@login_required
@require_POST
def make_bracket(request, league_id):
    """Create a playoff bracket from the final standings."""
    current_league = get_object_or_404(League, id=league_id)
    if not current_league.is_staff(request.user):
        raise Http404
    try:
        create_bracket(current_league)
    except ValueError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "The playoff bracket is ready.")
    return redirect("MainApp:league", league_id=league_id)


@login_required
@require_POST
def enter_bracket_score(request, league_id, game_id):
    """Let a player enter one final playoff score."""
    current_league = _get_league_for_user(request, league_id)
    bracket_game = get_object_or_404(
        BracketGame,
        id=game_id,
        league=current_league,
    )
    if not current_league.can_submit_scores():
        messages.error(request, "Score entry is locked or the deadline has passed.")
        return redirect("MainApp:league", league_id=league_id)
    form = GameScoreForm(data=request.POST)
    is_player = bracket_game.team_one and bracket_game.team_one.players.filter(
        id=request.user.id
    ).exists()
    is_player = is_player or (
        bracket_game.team_two
        and bracket_game.team_two.players.filter(id=request.user.id).exists()
    )
    if not is_player:
        raise Http404
    if bracket_game.is_scored():
        messages.error(request, "Submitted playoff scores cannot be changed.")
    elif form.is_valid():
        try:
            save_bracket_score(
                bracket_game,
                form.cleaned_data["team_one_score"],
                form.cleaned_data["team_two_score"],
                request.user,
            )
        except ValueError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, "Final playoff score saved.")
    else:
        for error in form.non_field_errors():
            messages.error(request, error)
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)
    return redirect("MainApp:league", league_id=league_id)


def spectator(request, code):
    """Show only a league's match scores on its public spectator page."""
    current_league = get_object_or_404(League, spectator_code=code.upper())
    games = current_league.games.select_related("team_one", "team_two")
    bracket_games = current_league.bracket_games.select_related("team_one", "team_two")
    return render(
        request,
        "MainApp/spectator.html",
        {
            "league": current_league,
            "games": games,
            "bracket_games": bracket_games,
        },
    )


@login_required
def join_qr(request, league_id):
    """Make a QR image that opens the private league join link."""
    current_league = _get_league_for_user(request, league_id)
    url = request.build_absolute_uri(
        reverse("MainApp:join_by_code", args=[current_league.join_code])
    )
    image = qrcode.make(url)
    output = io.BytesIO()
    image.save(output, format="PNG")
    return HttpResponse(output.getvalue(), content_type="image/png")


@login_required
def spectator_qr(request, league_id):
    """Make a QR image for the public spectator scoreboard."""
    current_league = _get_league_for_user(request, league_id)
    url = request.build_absolute_uri(
        reverse("MainApp:spectator", args=[current_league.spectator_code])
    )
    image = qrcode.make(url)
    output = io.BytesIO()
    image.save(output, format="PNG")
    return HttpResponse(output.getvalue(), content_type="image/png")
