from datetime import date, datetime, time

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import BracketGame, Game, League, Membership, PlayerProfile, Team
from .scheduling import create_bracket, create_schedule, create_teams, save_bracket_score


class LeaguePrivacyTests(TestCase):
    def setUp(self):
        self.player = User.objects.create_user(
            username="player",
            password="test-password-123",
        )
        self.other_player = User.objects.create_user(
            username="other",
            email="other@example.com",
            password="test-password-123",
        )
        self.league = League.objects.create(
            name="Beginner Women's League",
            organizer=self.other_player,
            skill=League.Skill.BEGINNER,
            division=League.Division.WOMENS,
            starts_on=date(2026, 6, 1),
            starts_at=time(18, 0),
        )

    def test_dashboard_only_lists_joined_leagues(self):
        Membership.objects.create(league=self.league, user=self.other_player)
        self.client.login(username="player", password="test-password-123")

        response = self.client.get(reverse("MainApp:dashboard"))

        self.assertNotContains(response, self.league.name)

    def test_nonmember_cannot_open_another_players_league(self):
        self.client.login(username="player", password="test-password-123")

        response = self.client.get(
            reverse("MainApp:league", args=[self.league.id])
        )

        self.assertEqual(response.status_code, 404)

    def test_player_can_join_with_code_but_not_see_unjoined_leagues(self):
        response = self.client.post(
            reverse("users:register"),
            {
                "username": "newplayer",
                "email": "newplayer@example.com",
                "gender": PlayerProfile.Gender.WOMAN,
                "password1": "a-strong-password-123",
                "password2": "a-strong-password-123",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            PlayerProfile.objects.filter(
                user__username="newplayer",
                gender=PlayerProfile.Gender.WOMAN,
            ).exists()
        )
        self.assertFalse(self.league.memberships.filter(user__username="newplayer").exists())

        response = self.client.post(
            reverse("MainApp:join_league"),
            {"code": self.league.join_code.lower()},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.league.memberships.filter(user__username="newplayer").exists())

    def test_regular_user_cannot_create_league_from_page_or_post(self):
        self.client.login(username="player", password="test-password-123")

        dashboard = self.client.get(reverse("MainApp:dashboard"))
        get_response = self.client.get(reverse("MainApp:new_league"))
        post_response = self.client.post(
            reverse("MainApp:new_league"),
            {"name": "Unauthorized League"},
        )

        self.assertNotContains(dashboard, "Create a league")
        self.assertEqual(get_response.status_code, 403)
        self.assertContains(
            get_response,
            "Only the site administrator can create leagues.",
            status_code=403,
        )
        self.assertEqual(post_response.status_code, 403)
        self.assertFalse(League.objects.filter(name="Unauthorized League").exists())

    def test_league_staff_can_remove_a_player_but_regular_members_cannot(self):
        membership = Membership.objects.create(
            league=self.league,
            user=self.player,
        )
        remove_url = reverse(
            "MainApp:remove_player",
            args=[self.league.id, self.player.id],
        )
        self.client.login(username="player", password="test-password-123")

        forbidden_response = self.client.post(remove_url)

        self.assertEqual(forbidden_response.status_code, 404)
        self.assertTrue(Membership.objects.filter(id=membership.id).exists())

        self.client.logout()
        self.client.login(username="other", password="test-password-123")
        page = self.client.get(reverse("MainApp:league", args=[self.league.id]))

        self.assertContains(page, "Remove")
        self.assertEqual(self.client.get(remove_url).status_code, 405)
        response = self.client.post(remove_url)

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Membership.objects.filter(id=membership.id).exists())
        self.client.logout()
        self.client.login(username="player", password="test-password-123")
        self.assertEqual(
            self.client.get(reverse("MainApp:league", args=[self.league.id])).status_code,
            404,
        )

    @override_settings(
        STORAGES={
            "default": {
                "BACKEND": "django.core.files.storage.FileSystemStorage",
            },
            "staticfiles": {
                "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
            },
        }
    )
    def test_superuser_can_sign_in_through_site_login_and_create_league(self):
        administrator = User.objects.create_superuser(
            username="siteadmin",
            email="admin@example.com",
            password="test-password-123",
        )
        login_response = self.client.post(
            reverse("users:login"),
            {"username": administrator.username, "password": "test-password-123"},
        )

        self.assertEqual(login_response.status_code, 302)
        self.assertEqual(
            self.client.get(reverse("admin:index")).status_code,
            200,
        )
        dashboard = self.client.get(reverse("MainApp:dashboard"))
        self.assertContains(dashboard, "Create a league")
        response = self.client.post(
            reverse("MainApp:new_league"),
            {
                "name": "Administrator League",
                "skill": League.Skill.BEGINNER,
                "division": League.Division.WOMENS,
                "event_type": League.EventType.LEAGUE,
                "starts_on": "2026-07-01",
                "starts_at": "18:00",
                "weeks": 1,
                "court_count": 1,
                "games_per_team": 3,
                "playoffs_enabled": False,
            },
        )

        self.assertEqual(response.status_code, 302)
        league = League.objects.get(name="Administrator League")
        self.assertEqual(league.organizer, administrator)
        self.assertFalse(league.memberships.filter(user=administrator).exists())

        join_response = self.client.post(
            reverse("MainApp:join_league"),
            {"code": league.join_code},
        )

        self.assertEqual(join_response.status_code, 302)
        self.assertTrue(league.memberships.filter(user=administrator).exists())

    def test_co_admin_can_manage_league_and_add_another_co_admin(self):
        co_admin = User.objects.create_user(
            username="coadmin",
            password="test-password-123",
        )
        next_co_admin = User.objects.create_user(
            username="nextadmin",
            password="test-password-123",
        )
        self.league.co_admins.add(co_admin)
        self.client.login(username="coadmin", password="test-password-123")

        page = self.client.get(reverse("MainApp:league", args=[self.league.id]))
        response = self.client.post(
            reverse("MainApp:add_co_admin", args=[self.league.id]),
            {"username": "nextadmin"},
        )

        self.assertEqual(page.status_code, 200)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.league.co_admins.filter(id=next_co_admin.id).exists())

    def test_spectator_page_does_not_show_player_account_names(self):
        Membership.objects.create(league=self.league, user=self.other_player)

        response = self.client.get(
            reverse("MainApp:spectator", args=[self.league.spectator_code])
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, self.other_player.username)
        self.assertNotContains(response, self.other_player.email)


class LeagueSchedulingTests(TestCase):
    def setUp(self):
        self.organizer = User.objects.create_user(
            username="organizer",
            password="test-password-123",
        )
        self.league = League.objects.create(
            name="Four Week League",
            organizer=self.organizer,
            skill=League.Skill.INTERMEDIATE,
            division=League.Division.MENS,
            starts_on=date(2026, 6, 1),
            starts_at=time(18, 0),
            weeks=4,
            court_count=8,
            games_per_team=16,
        )
        for number in range(4):
            Team.objects.create(
                league=self.league,
                name="Team " + str(number + 1),
                seed=number + 1,
            )

    def test_four_teams_can_be_scheduled_for_sixteen_games_per_team(self):
        create_schedule(self.league)

        self.assertEqual(self.league.games.count(), 32)
        for team in self.league.teams.all():
            games_for_team = self.league.games.filter(team_one=team).count()
            games_for_team += self.league.games.filter(team_two=team).count()
            self.assertEqual(games_for_team, 16)
        self.assertEqual(
            set(self.league.games.values_list("week", flat=True)),
            {1, 2, 3, 4},
        )
        self.assertLessEqual(
            max(self.league.games.values_list("court_number", flat=True)),
            8,
        )

    def test_schedule_rejects_games_that_do_not_fit_the_event_time(self):
        self.league.ends_at = time(19, 0)
        self.league.court_count = 1
        self.league.save()

        with self.assertRaisesMessage(ValueError, "will not fit"):
            create_schedule(self.league)

        self.assertEqual(self.league.games.count(), 0)

    def test_playoff_bracket_uses_completed_standings_and_advances_winner(self):
        self.league.playoffs_enabled = True
        self.league.save(update_fields=["playoffs_enabled"])
        create_schedule(self.league)
        self.league.games.update(team_one_score=11, team_two_score=5)

        create_bracket(self.league)

        self.assertEqual(self.league.bracket_games.count(), 3)
        first_round_game = self.league.bracket_games.get(round_number=1, slot=0)
        final_game = self.league.bracket_games.get(round_number=2, slot=0)
        self.assertIsNotNone(first_round_game.team_one_id)
        self.assertIsNotNone(first_round_game.team_two_id)

        save_bracket_score(first_round_game, 11, 5, self.organizer)
        final_game.refresh_from_db()
        self.assertIsNotNone(final_game.team_one_id)
        self.assertTrue(
            BracketGame.objects.filter(
                league=self.league,
                round_number=2,
                slot=0,
            ).exists()
        )

    def test_score_is_final_after_first_submission(self):
        first_player = User.objects.create_user(
            username="first_player",
            password="test-password-123",
        )
        second_player = User.objects.create_user(
            username="second_player",
            password="test-password-123",
        )
        first_team = self.league.teams.get(seed=1)
        second_team = self.league.teams.get(seed=2)
        first_team.players.add(first_player)
        second_team.players.add(second_player)
        Membership.objects.create(league=self.league, user=first_player)
        game = Game.objects.create(
            league=self.league,
            week=1,
            round_number=1,
            court_number=1,
            scheduled_at=timezone.make_aware(
                datetime.combine(self.league.starts_on, self.league.starts_at)
            ),
            team_one=first_team,
            team_two=second_team,
        )
        self.client.login(username="first_player", password="test-password-123")
        score_url = reverse(
            "MainApp:enter_score",
            args=[self.league.id, game.id],
        )

        self.client.post(
            score_url,
            {"team_one_score": 11, "team_two_score": 8},
        )
        game.refresh_from_db()
        self.assertEqual(game.team_one_score, 11)

        self.client.post(
            score_url,
            {"team_one_score": 4, "team_two_score": 11},
        )
        game.refresh_from_db()
        self.assertEqual(game.team_one_score, 11)
        self.assertEqual(game.team_two_score, 8)


class TeamCreationTests(TestCase):
    def setUp(self):
        self.organizer = User.objects.create_user(
            username="organizer",
            password="test-password-123",
        )
        self.league = League.objects.create(
            name="Women's Pool",
            organizer=self.organizer,
            skill=League.Skill.BEGINNER,
            division=League.Division.WOMENS,
            starts_on=date(2026, 6, 1),
            starts_at=time(18, 0),
        )

    def test_team_creation_requires_division_eligibility(self):
        for number in range(4):
            player = User.objects.create_user(
                username="player" + str(number),
                password="test-password-123",
            )
            Membership.objects.create(league=self.league, user=player)
            PlayerProfile.objects.create(
                user=player,
                gender=PlayerProfile.Gender.MAN,
            )

        with self.assertRaisesMessage(ValueError, "matching gender"):
            create_teams(self.league)

        self.assertEqual(self.league.teams.count(), 0)

    def test_staff_can_create_manual_teams_and_see_assigned_players(self):
        players = []
        for number in range(4):
            player = User.objects.create_user(
                username="manualplayer" + str(number),
                password="test-password-123",
            )
            Membership.objects.create(league=self.league, user=player)
            PlayerProfile.objects.create(
                user=player,
                gender=PlayerProfile.Gender.WOMAN,
            )
            players.append(player)

        self.client.login(username="organizer", password="test-password-123")
        manual_team_url = reverse("MainApp:make_manual_team", args=[self.league.id])
        first_response = self.client.post(
            manual_team_url,
            {"player_one": players[0].id, "player_two": players[1].id},
        )

        self.assertEqual(first_response.status_code, 302)
        first_team = self.league.teams.get(seed=1)
        self.assertSetEqual(
            set(first_team.players.values_list("id", flat=True)),
            {players[0].id, players[1].id},
        )

        page = self.client.get(reverse("MainApp:league", args=[self.league.id]))
        self.assertContains(page, "Team 1")
        self.assertContains(page, players[0].username)
        self.assertContains(page, players[1].username)
        self.assertContains(page, "Create team manually")

        duplicate_response = self.client.post(
            manual_team_url,
            {"player_one": players[0].id, "player_two": players[2].id},
        )

        self.assertEqual(duplicate_response.status_code, 302)
        self.assertEqual(self.league.teams.count(), 1)

        second_response = self.client.post(
            manual_team_url,
            {"player_one": players[2].id, "player_two": players[3].id},
        )

        self.assertEqual(second_response.status_code, 302)
        second_team = self.league.teams.get(seed=2)
        self.assertSetEqual(
            set(second_team.players.values_list("id", flat=True)),
            {players[2].id, players[3].id},
        )

    def test_manual_teams_require_staff_and_match_division(self):
        member = User.objects.create_user(
            username="manualmember",
            password="test-password-123",
        )
        other_player = User.objects.create_user(
            username="manualother",
            password="test-password-123",
        )
        Membership.objects.create(league=self.league, user=member)
        Membership.objects.create(league=self.league, user=other_player)
        PlayerProfile.objects.create(
            user=member,
            gender=PlayerProfile.Gender.WOMAN,
        )
        PlayerProfile.objects.create(
            user=other_player,
            gender=PlayerProfile.Gender.MAN,
        )
        manual_team_url = reverse("MainApp:make_manual_team", args=[self.league.id])

        self.client.login(username="manualmember", password="test-password-123")
        denied_response = self.client.post(
            manual_team_url,
            {"player_one": member.id, "player_two": other_player.id},
        )
        self.assertEqual(denied_response.status_code, 404)

        self.client.logout()
        self.client.login(username="organizer", password="test-password-123")
        invalid_pair_response = self.client.post(
            manual_team_url,
            {"player_one": member.id, "player_two": other_player.id},
        )

        self.assertEqual(invalid_pair_response.status_code, 302)
        self.assertEqual(self.league.teams.count(), 0)
