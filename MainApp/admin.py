from django.contrib import admin

from .models import BracketGame, Game, League, Membership, PlayerProfile, Team


admin.site.register(League)
admin.site.register(Membership)
admin.site.register(Team)
admin.site.register(Game)
admin.site.register(BracketGame)
admin.site.register(PlayerProfile)
