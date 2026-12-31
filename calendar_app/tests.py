from datetime import timedelta
from django.urls import reverse

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from .models import *
from .notifications import *


User = get_user_model()


class CalendarNotificationTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            username="calendar_owner",
            email="calendar_owner@example.com",
            password="test-password",
        )
        self.participant = User.objects.create_user(
            username="participant",
            email="participant@example.com",
            password="test-password",
        )
        self.second_participant = User.objects.create_user(
            username="second_participant",
            email="second_participant@example.com",
            password="test-password",
        )
        self.removed_participant = User.objects.create_user(
            username="removed_participant",
            email="removed_participant@example.com",
            password="test-password",
        )

        self.calendar, _ = Calendar.objects.get_or_create(
            user=self.owner,
        )

        start = timezone.now() + timedelta(days=1)

        self.event = CalendarEvent.objects.create(
            calendar=self.calendar,
            title="Test Meeting",
            start=start,
            end=start + timedelta(hours=1),
            event_type=CalendarEvent.EventType.MEETING,
        )

    def test_event_creation_notifies_participants(self):
        self.event.participants.add(
            self.participant,
            self.owner,
        )

        notify_event_created(
            self.event,
            self.owner,
        )

        notifications = CalendarNotification.objects.all()

        self.assertEqual(notifications.count(), 1)

        notification = notifications.first()

        self.assertEqual(
            notification.recipient,
            self.participant,
        )

        self.assertEqual(
            notification.notification_type,
            CalendarNotification.NotificationType.INVITED,
        )

        self.assertFalse(notification.is_read)

    def test_event_owner_does_not_receive_notification(self):
        self.event.participants.add(self.owner)

        notify_event_created(
            self.event,
            self.owner,
        )

        self.assertFalse(
            CalendarNotification.objects.filter(
                recipient=self.owner,
            ).exists()
        )

    def test_added_participant_receives_invitation(self):
        self.event.participants.add(self.participant)

        previous_ids = {self.participant.pk}

        self.event.participants.add(
            self.second_participant,
        )

        notify_event_updated(
            event=self.event,
            actor=self.owner,
            previous_participant_ids=previous_ids,
            event_details_changed=False,
        )

        notification = CalendarNotification.objects.get(
            recipient=self.second_participant,
        )

        self.assertEqual(
            notification.notification_type,
            CalendarNotification.NotificationType.INVITED,
        )

    def test_retained_participant_receives_update(self):
        self.event.participants.add(self.participant)

        previous_ids = {self.participant.pk}

        self.event.title = "Updated Meeting"
        self.event.save()

        notify_event_updated(
            event=self.event,
            actor=self.owner,
            previous_participant_ids=previous_ids,
            event_details_changed=True,
        )

        notification = CalendarNotification.objects.get(
            recipient=self.participant,
        )

        self.assertEqual(
            notification.notification_type,
            CalendarNotification.NotificationType.UPDATED,
        )

    def test_removed_participant_receives_notification(self):
        self.event.participants.add(
            self.participant,
            self.removed_participant,
        )

        previous_ids = {
            self.participant.pk,
            self.removed_participant.pk,
        }

        self.event.participants.remove(
            self.removed_participant,
        )

        notify_event_updated(
            event=self.event,
            actor=self.owner,
            previous_participant_ids=previous_ids,
            event_details_changed=False,
        )

        notification = CalendarNotification.objects.get(
            recipient=self.removed_participant,
        )

        self.assertEqual(
            notification.notification_type,
            CalendarNotification.NotificationType.REMOVED,
        )

    def test_event_cancellation_notifies_participants(self):
        self.event.participants.add(self.participant)

        notify_event_cancelled(
            self.event,
            self.owner,
        )

        notification = CalendarNotification.objects.get(
            recipient=self.participant,
        )

        self.assertEqual(
            notification.notification_type,
            CalendarNotification.NotificationType.CANCELLED,
        )

    def test_cancellation_notification_survives_event_deletion(self):
        self.event.participants.add(self.participant)

        notify_event_cancelled(
            self.event,
            self.owner,
        )

        self.event.delete()

        notification = CalendarNotification.objects.get(
            recipient=self.participant,
        )

        self.assertIsNone(notification.event)
        self.assertEqual(
            notification.event_title,
            "Test Meeting",
        )

    def test_notification_page_requires_login(self):
        response = self.client.get(
            reverse("calendar_notifications")
        )

        self.assertEqual(response.status_code, 302)


    def test_recipient_can_view_notifications(self):
        notification = CalendarNotification.objects.create(
            recipient=self.participant,
            actor=self.owner,
            event=self.event,
            event_title=self.event.title,
            notification_type=CalendarNotification.NotificationType.INVITED,
            message="You were invited to an event.",
        )

        self.client.force_login(self.participant)

        response = self.client.get(
            reverse("calendar_notifications")
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, notification.event_title)


    def test_user_cannot_mark_another_users_notification_read(self):
        notification = CalendarNotification.objects.create(
            recipient=self.participant,
            actor=self.owner,
            event=self.event,
            event_title=self.event.title,
            notification_type=CalendarNotification.NotificationType.INVITED,
            message="You were invited to an event.",
        )

        self.client.force_login(self.owner)

        response = self.client.post(
            reverse(
                "calendar_notification_read",
                args=[notification.id],
            )
        )

        self.assertEqual(response.status_code, 404)

        notification.refresh_from_db()
        self.assertFalse(notification.is_read)
