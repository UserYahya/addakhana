from django.urls import path

from . import views

app_name = "communities"

urlpatterns = [
    path("", views.community_list, name="list"),
    path("new/", views.community_create, name="create"),
    path("<slug:slug>/", views.community_detail, name="detail"),
    path("<slug:slug>/edit/", views.community_edit, name="edit"),
    path("<slug:slug>/members/add/", views.members_add, name="members_add"),
    path("<slug:slug>/members/import/", views.members_import, name="members_import"),
    path("<slug:slug>/members/<int:user_id>/remove/", views.member_remove, name="member_remove"),
    path("<slug:slug>/roles/", views.roles, name="roles"),
    path("<slug:slug>/roles/<int:role_id>/remove/", views.role_remove, name="role_remove"),
    path("<slug:slug>/join/", views.join_request, name="join"),
    path("<slug:slug>/requests/<int:pk>/<str:decision>/", views.join_decide, name="join_decide"),
]
