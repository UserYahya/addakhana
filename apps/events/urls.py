from django.urls import path

from . import views

app_name = "events"

urlpatterns = [
    path("events/manage/", views.manage_list, name="manage"),
    path("events/new/", views.event_create, name="create"),
    path("events/propose/", views.event_create, {"proposal": True}, name="propose"),
    path("me/history/", views.history, name="history"),
    path("i/<str:token>/", views.invite, name="invite"),
    path("e/<slug:slug>/", views.event_detail, name="detail"),
    path("e/<slug:slug>/edit/", views.event_edit, name="edit"),
    path("e/<slug:slug>/publish/", views.event_publish, name="publish"),
    path("e/<slug:slug>/submit/", views.event_submit, name="submit"),
    path("e/<slug:slug>/review/", views.event_review, name="review"),
    path("e/<slug:slug>/notify/<int:rev_id>/", views.notify_change, name="notify_change"),
    path("e/<slug:slug>/cancel/", views.event_cancel, name="cancel"),
    path("e/<slug:slug>/message/", views.event_message, name="message"),
    path("e/<slug:slug>/register/", views.event_register, name="register"),
    path("e/<slug:slug>/decline/", views.event_decline, name="decline"),
    path("e/<slug:slug>/unregister/", views.event_unregister, name="unregister"),
    path("e/<slug:slug>/ticket/", views.event_ticket, name="ticket"),
    path("e/<slug:slug>/calendar.ics", views.event_ics, name="ics"),
    path("e/<slug:slug>/registrations/", views.registrations, name="registrations"),
    path("e/<slug:slug>/registrations.csv", views.registrations_csv, name="registrations_csv"),
    path("e/<slug:slug>/registrations/<int:reg_id>/phone/", views.reveal_phone, name="reveal_phone"),
    path("e/<slug:slug>/registrations/<int:reg_id>/decide/", views.decide_registration, name="decide_registration"),
    path("e/<slug:slug>/checkin/", views.checkin, name="checkin"),
    path("e/<slug:slug>/checkin/<int:reg_id>/toggle/", views.checkin_toggle, name="checkin_toggle"),
    path("e/<slug:slug>/checkin/code/", views.checkin_code, name="checkin_code"),
    path("e/<slug:slug>/checkin/walkin/", views.checkin_walkin, name="checkin_walkin"),
    path("e/<slug:slug>/photo-list/", views.photo_list, name="photo_list"),
    path("e/<slug:slug>/notes/", views.event_notes, name="notes"),
    path("e/<slug:slug>/claim/", views.claim_attendance, name="claim"),
    path("e/<slug:slug>/claims/<int:reg_id>/", views.confirm_claim, name="confirm_claim"),
    path("e/<slug:slug>/change-request/", views.change_request, name="change_request"),
    path("e/<slug:slug>/change-request/<int:pk>/", views.change_request_decide, name="change_request_decide"),
]
