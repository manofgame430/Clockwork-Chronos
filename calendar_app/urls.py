from django.urls import path
from . import views

urlpatterns = [
    path("", views.calendar_view, name="calendar"),

    path("events/new/", views.event_create_view, name="calendar_event_create",),

    path("events/<int:event_id>/", views.event_detail_view, name="calendar_event_detail",),

    path("events/<int:event_id>/edit/", views.event_edit_view, name="calendar_event_edit",),

    path("events/<int:event_id>/delete/", views.event_delete_view, name="calendar_event_delete",),

    path("notifications/", views.notification_list_view, name="calendar_notifications",),

    path("notifications/read-all/", views.notification_mark_all_read_view, name="calendar_notifications_read_all",),

    path("notifications/<int:notification_id>/read/", views.notification_mark_read_view, name="calendar_notification_read",),
]
