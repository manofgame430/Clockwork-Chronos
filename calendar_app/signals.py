from django.conf import settings
from django.db.models.signals import post_save, post_migrate
from django.dispatch import receiver

from .models import *


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_user_calendar(sender, instance, created, **kwargs):
    if created:
        Calendar.objects.get_or_create(
            user=instance
        )


@receiver(post_migrate)
def create_missing_calendars(sender, **kwargs):
    if sender.name != "calendar_app":
        return

    User = sender.apps.get_model(
        settings.AUTH_USER_MODEL.split(".")[0],
        settings.AUTH_USER_MODEL.split(".")[1],
    )

    for user in User.objects.all().iterator():
        Calendar.objects.get_or_create(
            user_id=user.pk
        )
