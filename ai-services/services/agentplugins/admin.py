from django.contrib import admin

from .models import McpServer, Skill


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ("name", "title", "project_id", "updated_at")
    search_fields = ("name", "title", "project_id")


@admin.register(McpServer)
class McpServerAdmin(admin.ModelAdmin):
    list_display = ("name", "project_id", "url", "auth", "updated_at")
    search_fields = ("name", "url", "project_id")
    exclude = ("key",)
