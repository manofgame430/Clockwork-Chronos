
from .models import CalendarNotification


def create_event_notification(
    *,
    recipient,
    actor,
    event,
    notification_type,
    message,
):
    """
    Create one notification for one event participant.
    Never notify the event owner.
    """

    if recipient.pk == event.calendar.user_id:
        return None

    return CalendarNotification.objects.create(
        recipient=recipient,
        actor=actor,
        event=event,
        event_title=event.title,
        notification_type=notification_type,
        message=message,
    )


def notify_event_created(event, actor):
    for participant in event.participants.exclude(
        pk=event.calendar.user_id
    ):
        create_event_notification(
            recipient=participant,
            actor=actor,
            event=event,
            notification_type=(
                CalendarNotification.NotificationType.INVITED
            ),
            message=f"You were invited to '{event.title}'.",
        )


def notify_event_updated(
    event,
    actor,
    previous_participant_ids,
    event_details_changed,
):
    current_participants = {
        user.pk: user
        for user in event.participants.all()
        if user.pk != event.calendar.user_id
    }

    previous_ids = set(previous_participant_ids)
    current_ids = set(current_participants)

    added_ids = current_ids - previous_ids
    removed_ids = previous_ids - current_ids
    retained_ids = current_ids & previous_ids

    # Notify newly invited participants.
    for user_id in added_ids:
        create_event_notification(
            recipient=current_participants[user_id],
            actor=actor,
            event=event,
            notification_type=(
                CalendarNotification.NotificationType.INVITED
            ),
            message=f"You were invited to '{event.title}'.",
        )

    # Notify participants who remain on the event if its details changed.
    if event_details_changed:
        for user_id in retained_ids:
            create_event_notification(
                recipient=current_participants[user_id],
                actor=actor,
                event=event,
                notification_type=(
                    CalendarNotification.NotificationType.UPDATED
                ),
                message=f"The event '{event.title}' has been updated.",
            )

    # Notify participants who were removed.
    if removed_ids:
        from django.contrib.auth import get_user_model

        User = get_user_model()

        removed_users = User.objects.filter(pk__in=removed_ids)

        for user in removed_users:
            create_event_notification(
                recipient=user,
                actor=actor,
                event=event,
                notification_type=(
                    CalendarNotification.NotificationType.REMOVED
                ),
                message=f"You were removed from '{event.title}'.",
            )


def notify_event_cancelled(event, actor):
    for participant in event.participants.exclude(
        pk=event.calendar.user_id
    ):
        create_event_notification(
            recipient=participant,
            actor=actor,
            event=event,
            notification_type=(
                CalendarNotification.NotificationType.CANCELLED
            ),
            message=f"The event '{event.title}' has been cancelled.",
        )

def notify_project_invitation_accepted(*, project, actor, inviter):
    recipients = {actor.pk: actor, inviter.pk: inviter}

    for recipient in recipients.values():
        if recipient.pk == actor.pk:
            message = f"You successfully joined '{project.name}'."
        else:
            message = (
                f"{actor.username} accepted your invitation "
                f"to join '{project.name}'."
            )

        CalendarNotification.objects.create(
            recipient=recipient,
            actor=actor,
            event=None,
            event_title=project.name,
            notification_type=(
                CalendarNotification.NotificationType.PROJECT_JOINED
            ),
            message=message,
        )

def notify_project_invitation_sent(*, invitation):
    recipient = invitation.invited_user

    # Only existing accounts can receive in-app notifications.
    if recipient is None:
        return None

    return CalendarNotification.objects.create(
        recipient=recipient,
        actor=invitation.invited_by,
        event=None,
        project_invitation=invitation,
        event_title=invitation.project.name,
        notification_type=(
            CalendarNotification.NotificationType.PROJECT_INVITED
        ),
        message=(
            f"{invitation.invited_by.username} invited you to join "
            f"'{invitation.project.name}'."
        ),
    )

def notify_project_invitation_declined(*, invitation, actor, reason=""):
    inviter = invitation.invited_by

    # Do not notify someone about their own action.
    if inviter.pk == actor.pk:
        return None

    message = (
        f"{actor.username} declined your invitation "
        f"to join '{invitation.project.name}'."
    )

    return CalendarNotification.objects.create(
        recipient=inviter,
        actor=actor,
        event=None,
        project_invitation=invitation,
        event_title=invitation.project.name,
        notification_type=(
            CalendarNotification.NotificationType.PROJECT_DECLINED
        ),
        message=message,
    )