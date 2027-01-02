"""URL map for Medigurdian.

The original URLs are preserved (``/smart-dashboard/``, ``/save-emergency/``,
``/pause/<id>/`` …) so existing bookmarks keep working, but every state change
is now POST-only and every page has a namespace-free name used by templates.
"""

from django.urls import path
from django.views.generic import TemplateView

from . import views

from . import android, push, releases, family

from .views.notifications import notification_taken

from .views.profile import profile_photo

from .views import smart

urlpatterns = [
    path("medicine/<int:med_id>/photo/", family.photo, name="medicine_photo"),
    path("health/planner/", smart.planner, name="planner"),
    path("health/planner/<int:pk>/", smart.planner, name="edit_visit"),
    path("health/planner/<int:pk>/cancel/", smart.cancel, name="cancel_visit"),
    path("health/report.pdf", smart.report, name="monthly_pdf"),
    path("android/releases/latest.json", releases.latest),
    path("android/releases/Mediguardian.apk", releases.download),
    path("android/sign-in/<str:challenge>/", android.browser),
    path("android/exchange/", android.exchange),
    path("android/taken/", android.taken),
    path("android/schedule/", android.schedule),
    path("profile/avatar.jpg", profile_photo, name="my_avatar"),
    path("notifications/<int:notification_id>/taken/", notification_taken, name="notification_taken"),
    path("api/push-preview/", push.push_preview),
    path("api/push-taken/", push.push_taken),
    path("health/reminder-clock/", push.clock_health),
    path("care.webmanifest", push.manifest),
    path("app-icon/<int:size>.png", push.icon),
    path("care-worker.js", push.worker),
    path("api/device/", push.device),
    path("api/push-receipt/", push.receipt),
    path("api/push-tick/", push.tick),
    path("privacy/", TemplateView.as_view(template_name="privacy.html"), name="privacy"),
    path("terms/", TemplateView.as_view(template_name="terms.html"), name="terms"),
    # ------------------------------------------------------------------ core
    path("", views.home, name="home"),
    path("login/", views.login_view, name="login"),
    path("signup/", views.signup_view, name="signup"),
    path("logout/", views.logout_view, name="logout"),
    path("onboarding/", views.onboarding, name="onboarding"),
    path("healthz/", views.health_check, name="health_check"),
    path("export/my-data/", views.export_data, name="export_data"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("smart-dashboard/", views.smart_dashboard, name="smart_dashboard"),
    # -------------------------------------------------------------- profile
    path("profile/", views.profile_view, name="profile"),
    path("profile/edit/", views.profile_edit_view, name="profile_edit"),
    path("profile/edit/save/", views.profile_edit_submit, name="profile_edit_submit"),
    path("profile/photo/", views.profile_photo_upload_view, name="profile_photo_upload"),
    path("profile/password/", views.change_password, name="change_password"),
    # ------------------------------------------------------------- medicines
    path("medicine/add/", views.add_medicine, name="add_medicine"),
    path("medicine/add/submit/", views.add_medicine_submit, name="add_medicine_submit"),
    path("medicine/manage/", views.manage_medicine, name="manage_medicine"),
    path("medicine/<int:med_id>/", views.medicine_detail, name="medicine_detail"),
    path("medicine/edit/<int:med_id>/", views.edit_medicine, name="edit_medicine"),
    path(
        "medicine/edit/<int:med_id>/save/",
        views.edit_medicine_submit,
        name="edit_medicine_submit",
    ),
    path("pause/<int:med_id>/", views.pause_medicine, name="pause_medicine"),
    path("resume/<int:med_id>/", views.resume_medicine, name="resume_medicine"),
    path("complete/<int:med_id>/", views.complete_medicine, name="complete_medicine"),
    path("delete/<int:med_id>/", views.delete_medicine, name="delete_medicine"),
    path(
        "medicine/toggle-status/",
        views.toggle_medicine_status,
        name="toggle_medicine_status",
    ),
    path("medicine/<int:log_id>/dose/", views.mark_dose, name="mark_dose"),
    path("reminder/", views.reminder_view, name="reminder"),
    path(
        "reminder/toggle-setting/",
        views.toggle_reminder_setting,
        name="toggle_reminder_setting",
    ),
    path("api/adherence-update/", views.adherence_api, name="adherence_api"),
    # ------------------------------------------------------------- emergency
    path("emergency/", views.emergency, name="emergency"),
    path("save-emergency/", views.save_emergency_contact, name="save_emergency_contact"),
    path(
        "emergency/contacts/<int:contact_id>/delete/",
        views.delete_emergency_contact,
        name="delete_emergency_contact",
    ),
    path(
        "emergency/contacts/<int:contact_id>/primary/",
        views.make_primary,
        name="make_primary_contact",
    ),
    path("emergency/sos/", views.sos_start, name="sos_start"),
    path("quick-call/", views.quick_call, name="quick_call"),
    # ---------------------------------------------------------------- health
    path("health/", views.health_overview, name="health_overview"),
    path("health/add/", views.add_health_record, name="add_health_record"),
    path(
        "health/records/<int:record_id>/delete/",
        views.delete_health_record,
        name="delete_health_record",
    ),
    path("health/series/<slug:metric>/", views.health_series_api, name="health_series"),
    path(
        "health/medical-profile/",
        views.save_medical_profile,
        name="save_medical_profile",
    ),
    path("health/documents/", views.upload_document, name="upload_document"),
    path(
        "health/documents/<int:document_id>/delete/",
        views.delete_document,
        name="delete_document",
    ),
    # ------------------------------------------------------------------ care
    path("care/", views.care_circle, name="care_circle"),
    path("care/hub/", views.care_hub, name="care_hub"),
    path("care/invite/", views.invite_member, name="care_invite"),
    path(
        "care/invitation/<str:token>/",
        views.accept_invitation,
        name="care_accept",
    ),
    path(
        "care/<int:link_id>/permissions/",
        views.update_link_permissions,
        name="care_update_permissions",
    ),
    path("care/<int:link_id>/revoke/", views.revoke_access, name="care_revoke"),
    path(
        "care/invitation/<int:invitation_id>/cancel/",
        views.cancel_invitation,
        name="care_cancel_invitation",
    ),
    # --------------------------------------------------------- notifications
    path("notifications/", views.notification_list, name="notification_list"),
    path(
        "notifications/<int:notification_id>/read/",
        views.mark_read,
        name="notification_read",
    ),
    path("notifications/read-all/", views.mark_all_read, name="notification_read_all"),
    path("api/notifications/", views.notification_feed, name="notification_feed"),
    # ------------------------------------------------------------- assistant
    path("assistant/", views.assistant, name="assistant"),
    path("assistant/ask/", views.ask, name="assistant_ask"),
    path(
        "assistant/new/",
        views.new_conversation,
        name="assistant_new_conversation",
    ),
    path("nearby-pharmacy/", views.nearby_pharmacy_view, name="nearby_pharmacy"),
]
