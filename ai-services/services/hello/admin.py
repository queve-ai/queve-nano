from django.contrib import admin

from .models import Greeting


@admin.register(Greeting)
class GreetingAdmin(admin.ModelAdmin):
    list_display = ("project_id", "name", "created_at")
    search_fields = ("project_id", "name")
