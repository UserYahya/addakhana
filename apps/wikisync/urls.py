from django.urls import path

from . import views

app_name = "wikisync"

urlpatterns = [
    path("wiki/connect/", views.connect, name="connect"),
    path("wiki/callback/", views.callback, name="callback"),
    path("e/<slug:slug>/wiki/", views.review, name="review"),
]
