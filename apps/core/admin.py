from django.contrib import admin

from apps.notify.models import MessageTemplate

from .models import AuditLog, SiteSettings, TechLog


@admin.register(MessageTemplate)
class MessageTemplateAdmin(admin.ModelAdmin):
    list_display = ("key", "channel", "subject", "updated_at")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "target_type", "target_id")
    list_filter = ("action",)

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(TechLog)
admin.site.register(SiteSettings)
admin.site.site_header = "আড্ডাখানা · ডেটাবেস প্রশাসন"
