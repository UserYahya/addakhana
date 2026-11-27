from django.contrib import admin
from django.urls import include, path

from apps.core import manage_views, views

core_patterns = (
    [
        path("", views.home, name="home"),
        path("privacy/", views.privacy, name="privacy"),
        path("conduct/", views.conduct, name="conduct"),
        path("report/", views.report_concern, name="report"),
    ],
    "core",
)

manage_patterns = (
    [
        path("", manage_views.health_view, name="health"),
        path("settings/", manage_views.settings_view, name="settings"),
        path("logs/", manage_views.logs_view, name="logs"),
        path("audit/", manage_views.audit_view, name="audit"),
        path("notifications/", manage_views.notifications_view, name="notifications"),
        path("notifications/<int:pk>/retry/", manage_views.retry_notification, name="retry_notification"),
        path("users/", manage_views.users_view, name="users"),
        path("users/ban/", manage_views.ban_user, name="ban"),
        path("users/<int:pk>/superadmin/", manage_views.toggle_superadmin, name="toggle_superadmin"),
        path("bans/<int:pk>/lift/", manage_views.unban, name="unban"),
        path("concerns/", manage_views.concerns_view, name="concerns"),
    ],
    "manage",
)

urlpatterns = [
    path("", include(core_patterns)),
    path("accounts/", include("apps.accounts.urls")),
    path("communities/", include("apps.communities.urls")),
    path("manage/", include(manage_patterns)),
    path("", include("apps.events.urls")),
    path("", include("apps.wikisync.urls")),
    path("hooks/brevo/<str:token>/", views.brevo_webhook, name="brevo_webhook"),
    path("healthz", views.healthz, name="healthz"),
    path("django-admin/", admin.site.urls),
]

handler404 = "django.views.defaults.page_not_found"
