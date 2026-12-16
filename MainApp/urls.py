from django.urls import path

from . import views


app_name = "MainApp"

urlpatterns = [
    path("", views.index, name="index"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("leagues/new/", views.new_league, name="new_league"),
    path("leagues/join/", views.join_league, name="join_league"),
    path("leagues/join/<str:code>/", views.join_by_code, name="join_by_code"),
    path("leagues/<int:league_id>/", views.league, name="league"),
    path("leagues/<int:league_id>/teams/", views.make_teams, name="make_teams"),
    path(
        "leagues/<int:league_id>/teams/manual/",
        views.make_manual_team,
        name="make_manual_team",
    ),
    path("leagues/<int:league_id>/schedule/", views.make_schedule, name="make_schedule"),
    path("leagues/<int:league_id>/lock-scores/", views.lock_scores, name="lock_scores"),
    path("leagues/<int:league_id>/players/", views.add_player, name="add_player"),
    path(
        "leagues/<int:league_id>/players/<int:player_id>/remove/",
        views.remove_player,
        name="remove_player",
    ),
    path("leagues/<int:league_id>/co-admins/", views.add_co_admin, name="add_co_admin"),
    path(
        "leagues/<int:league_id>/games/<int:game_id>/score/",
        views.enter_score,
        name="enter_score",
    ),
    path("leagues/<int:league_id>/bracket/", views.make_bracket, name="make_bracket"),
    path(
        "leagues/<int:league_id>/bracket/<int:game_id>/score/",
        views.enter_bracket_score,
        name="enter_bracket_score",
    ),
    path("leagues/<int:league_id>/join-qr.png", views.join_qr, name="join_qr"),
    path(
        "leagues/<int:league_id>/spectator-qr.png",
        views.spectator_qr,
        name="spectator_qr",
    ),
    path("watch/<str:code>/", views.spectator, name="spectator"),
]
