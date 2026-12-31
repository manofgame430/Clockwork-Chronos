from .models import CalendarNotification


def calendar_notification_context(request):
    if not request.user.is_authenticated:
        return {
            "calendar_unread_notification_count": 0,
            "calendar_recent_notifications": [],
        }

    notifications = CalendarNotification.objects.filter(
        recipient=request.user
    )

    return {
        "calendar_unread_notification_count": notifications.filter(
            is_read=False
        ).count(),
        "calendar_recent_notifications": notifications.select_related(
            "actor", "event"
        )[:5],
    }