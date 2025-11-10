from django.contrib import admin

from .models import TelegramAccount


@admin.register(TelegramAccount)
class TelegramAccountAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "phone_number",
        "status",
        "is_active",
        "invites_per_hour",
        "flood_wait_seconds",
        "last_used_at",
        "created_at",
    )
    list_filter = ("is_active", "status")
    search_fields = ("name", "phone_number", "description")
    readonly_fields = (
        "last_used_at",
        "last_login_at",
        "created_at",
        "updated_at",
        "wait_until",
        "flood_wait_seconds",
        "last_error",
        "status",
    )
