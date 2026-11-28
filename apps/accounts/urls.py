from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.login_page, name="login"),
    path("login/start/", views.oauth_start, name="oauth_start"),
    path("oauth/callback/", views.oauth_callback, name="oauth_callback"),
    path("logout/", views.logout_view, name="logout"),
    path("dev-login/", views.dev_login, name="dev_login"),
    path("onboarding/", views.onboarding, name="onboarding"),
    path("profile/", views.profile, name="profile"),
    path("profile/photo/", views.avatar, name="avatar"),
    path("profile/photo/preview/", views.avatar_preview, name="avatar_preview"),
    path("verify-email/<str:token>/", views.verify_email, name="verify_email"),
    path("verify-phone/", views.verify_phone, name="verify_phone"),
    path("export/", views.export_data, name="export"),
    path("delete/", views.delete_account, name="delete"),
]
