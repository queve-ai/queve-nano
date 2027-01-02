from django.contrib import admin

from .models import Purge


@admin.register(Purge)
class PurgeAdmin(admin.ModelAdmin):
    """What the purge of the chat deleted each day (purge.py): only to read."""

    list_display = ("day", "done", "at", "counts")
    readonly_fields = ("day", "done", "at", "counts")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
