from django.conf import settings
from django.db import models
from django.core.exceptions import ValidationError
from django.utils import timezone


class Calendar(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="calendar",
    )

    name = models.CharField(
        max_length=100,
        default="My Calendar",
    )

    timezone = models.CharField(
        max_length=100,
        default="UTC",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username}'s calendar"


class CalendarEvent(models.Model):

    class EventType(models.TextChoices):
        MEETING = "meeting", "Meeting"
        WORK = "work", "Work"
        PERSONAL = "personal", "Personal"
        TIME_OFF = "time_off", "Time Off"
        OTHER = "other", "Other"

    calendar = models.ForeignKey(
        Calendar,
        on_delete=models.CASCADE,
        related_name="events",
    )

    title = models.CharField(max_length=150)

    description = models.TextField(blank=True)

    start = models.DateTimeField()

    end = models.DateTimeField()

    event_type = models.CharField(
        max_length=20,
        choices=EventType.choices,
        default=EventType.OTHER,
    )

    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="calendar_events",
    )

    task = models.ForeignKey(
        "projects.Task",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="calendar_events",
    )

    participants = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="calendar_events",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["start"]
        indexes = [
            models.Index(fields=["start", "end"]),
            models.Index(fields=["calendar", "start"]),
        ]

    def clean(self):
        super().clean()

        if self.start and self.end and self.end <= self.start:
            raise ValidationError({
                "end": "The event must end after it starts."
            })

        if self.task_id and self.project_id:
            if self.task.project_id != self.project_id:
                raise ValidationError({
                    "task": "The selected task must belong to the selected project."
                })

    def __str__(self):
        return self.title



class CalendarNotification(models.Model):

    class NotificationType(models.TextChoices):
        INVITED = "invited", "Event invitation"
        UPDATED = "updated", "Event updated"
        REMOVED = "removed", "Removed from event"
        CANCELLED = "cancelled", "Event cancelled"
        PROJECT_JOINED = "project_joined", "Project invitation accepted"
        PROJECT_INVITED = "project_invited", "Project invitation received"
        PROJECT_DECLINED = "project_declined", "Project invitation declined"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="calendar_notifications",
    )

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sent_calendar_notifications",
    )

    event = models.ForeignKey(
        CalendarEvent,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )

    event_title = models.CharField(max_length=150)

    project_invitation = models.ForeignKey(
    "projects.ProjectInvitation",
    on_delete=models.SET_NULL,
    null=True,
    blank=True,
    related_name="notifications",
    )

    notification_type = models.CharField(
        max_length=20,
        choices=NotificationType.choices,
    )

    message = models.CharField(max_length=255)

    is_read = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "is_read", "created_at"]),
        ]

    def __str__(self):
        return f"{self.recipient} - {self.message}"
