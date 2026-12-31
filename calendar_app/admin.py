from django.contrib import admin
from .models import *


class CalendarEventInline(admin.TabularInline):
    model = CalendarEvent
    extra = 0


@admin.register(Calendar)
class CalendarAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "name",
        "timezone",
        "created_at",
    )

    search_fields = (
        "user__username",
        "user__email",
        "name",
    )

    inlines = [CalendarEventInline]


@admin.register(CalendarEvent)
class CalendarEventAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "calendar",
        "event_type",
        "start",
        "end",
    )

    list_filter = (
        "event_type",
        "start",
    )

    search_fields = (
        "title",
        "description",
        "calendar__user__username",
    )

    filter_horizontal = ("participants",)
