from django.contrib import admin

from .models import Collection, Document, DocumentVersion


@admin.register(Collection)
class CollectionAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "project", "default_visibility", "public_approved", "public_requested")
    list_filter = ("public_approved", "public_requested", "template")
    search_fields = ("name", "slug", "project__slug")


class VersionInline(admin.TabularInline):
    model = DocumentVersion
    fields = ("number", "status", "original_name", "converter", "created_at", "published_at")
    readonly_fields = fields
    extra = 0
    can_delete = False


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "collection", "visibility", "current_version", "in_force")
    search_fields = ("title", "slug", "collection__slug")
    inlines = [VersionInline]
    raw_id_fields = ("current_version",)
