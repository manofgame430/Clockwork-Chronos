import calendar
from datetime import date, timedelta, datetime
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from .models import *
from .forms import CalendarEventForm
from django.views.decorators.http import require_POST
from .notifications import *



def get_calendar_events(user):
    return (
        CalendarEvent.objects
        .filter(
            Q(calendar__user=user) |
            Q(participants=user)
        )
        .select_related(
            "calendar__user",
            "project",
            "task",
        )
        .prefetch_related("participants")
        .distinct()
    )


@login_required
def calendar_view(request):

    today = timezone.localdate()

    selected_date_string = request.GET.get("date")

    try:
        selected_date = (
            date.fromisoformat(selected_date_string)
            if selected_date_string
            else today
        )
    except ValueError:
        selected_date = today

    mode = request.GET.get("view", "month")

    if mode not in ("month", "week", "day"):
        mode = "month"

    events = get_calendar_events(request.user)

    if mode == "month":

        first_day = selected_date.replace(day=1)

        last_day = (
            first_day.replace(
                year=first_day.year + 1,
                month=1,
            )
            if first_day.month == 12
            else first_day.replace(month=first_day.month + 1)
        )

        month_start = first_day - timedelta(
            days=first_day.weekday()
        )

        month_end = last_day + timedelta(
            days=(6 - last_day.weekday())
        )

        visible_events = events.filter(
            start__lt=timezone.make_aware(
                datetime.combine(last_day, datetime.min.time())
            ),
            end__gt=timezone.make_aware(
                datetime.combine(first_day, datetime.min.time())
            ),
        )

        weeks = calendar.Calendar(
            firstweekday=0
        ).monthdatescalendar(
            selected_date.year,
            selected_date.month,
        )

        previous_date = (
            first_day - timedelta(days=1)
        ).replace(day=1)

        next_date = last_day

    elif mode == "week":

        week_start = selected_date - timedelta(
            days=selected_date.weekday()
        )

        week_end = week_start + timedelta(days=7)

        visible_events = events.filter(
            start__lt=timezone.make_aware(
                datetime.combine(week_end, datetime.min.time())
            ),
            end__gt=timezone.make_aware(
                datetime.combine(week_start, datetime.min.time())
            ),
        )

        weeks = [[
            week_start + timedelta(days=i)
            for i in range(7)
        ]]

        previous_date = selected_date - timedelta(days=7)
        next_date = selected_date + timedelta(days=7)

    else:

        day_start = timezone.make_aware(
            datetime.combine(
                selected_date,
                timezone.datetime.min.time(),
            )
        )

        day_end = day_start + timedelta(days=1)

        visible_events = events.filter(
            start__lt=day_end,
            end__gt=day_start,
        )

        weeks = [[selected_date]]

        previous_date = selected_date - timedelta(days=1)
        next_date = selected_date + timedelta(days=1)

    visible_events = visible_events.order_by("start")

    events_by_day = {}

    for event in visible_events:
        current_day = max(
            timezone.localtime(event.start).date(),
            weeks[0][0],
        )

        final_day = min(
            (
                timezone.localtime(event.end)
                - timedelta(microseconds=1)
            ).date(),
            weeks[-1][-1],
        )

        while current_day <= final_day:
            events_by_day.setdefault(current_day, []).append(event)
            current_day += timedelta(days=1)

    return render(
        request,
        "calendar_app/calendar.html",
        {
            "weeks": weeks,
            "events_by_day": events_by_day,
            "selected_date": selected_date,
            "mode": mode,
            "previous_date": previous_date,
            "next_date": next_date,
            "today": today,
            "month_name": selected_date.strftime("%B %Y"),
        }
    )



@login_required
def event_create_view(request):

    calendar_obj, _ = Calendar.objects.get_or_create(
        user=request.user
    )

    if request.method == "POST":
        form = CalendarEventForm(
            request.POST,
            user=request.user,
        )

        if form.is_valid():
            event = form.save(commit=False)
            event.calendar = calendar_obj
            event.save()
            form.save_m2m()

            notify_event_created(
                event,
                request.user,
            )

            messages.success(
                request,
                "Calendar event created successfully."
            )

            return redirect("calendar")
    else:
        form = CalendarEventForm(user=request.user)

    return render(
        request,
        "calendar_app/event_form.html",
        {
            "form": form,
            "event": None,
        }
    )



@login_required
def event_detail_view(request, event_id):

    event = get_object_or_404(
        get_calendar_events(request.user),
        pk=event_id,
    )

    can_edit = event.calendar.user_id == request.user.id

    return render(
        request,
        "calendar_app/event_detail.html",
        {
            "event": event,
            "can_edit": can_edit,
        }
    )



@login_required
def event_edit_view(request, event_id):

    event = get_object_or_404(
        CalendarEvent,
        pk=event_id,
        calendar__user=request.user,
    )

    if request.method == "POST":

        previous_participant_ids = set(
            event.participants.values_list(
                "pk",
                flat=True,
            )
        )

        previous_details = (
            event.title,
            event.description,
            event.start,
            event.end,
            event.event_type,
            event.project_id,
            event.task_id,
        )

        form = CalendarEventForm(
            request.POST,
            instance=event,
            user=request.user,
        )

        if form.is_valid():

            event = form.save()

            current_details = (
                event.title,
                event.description,
                event.start,
                event.end,
                event.event_type,
                event.project_id,
                event.task_id,
            )

            event_details_changed = (
                previous_details != current_details
            )

            notify_event_updated(
                event=event,
                actor=request.user,
                previous_participant_ids=previous_participant_ids,
                event_details_changed=event_details_changed,
            )

            messages.success(
                request,
                "Calendar event updated successfully."
            )

            return redirect(
                "calendar_event_detail",
                event_id=event.id,
            )

    else:
        form = CalendarEventForm(
            instance=event,
            user=request.user,
        )

    return render(
        request,
        "calendar_app/event_form.html",
        {
            "form": form,
            "event": event,
        }
    )




@login_required
def event_delete_view(request, event_id):

    event = get_object_or_404(
        CalendarEvent,
        pk=event_id,
        calendar__user=request.user,
    )

    if request.method == "POST":

        notify_event_cancelled(
            event,
            request.user,
        )

        event.delete()

        messages.success(
            request,
            "Calendar event deleted successfully."
        )

        return redirect("calendar")

    return render(
        request,
        "calendar_app/event_confirm_delete.html",
        {"event": event}
    )



@login_required
def notification_list_view(request):

    notifications = CalendarNotification.objects.filter(
        recipient=request.user
    ).select_related("actor", "event")

    unread_count = notifications.filter(
        is_read=False
    ).count()

    return render(
        request,
        "calendar_app/notifications.html",
        {
            "notifications": notifications,
            "unread_count": unread_count,
        }
    )


@login_required
@require_POST
def notification_mark_read_view(request, notification_id):
    notification = get_object_or_404(
        CalendarNotification,
        pk=notification_id,
        recipient=request.user,
    )

    notification.is_read = True
    notification.save(update_fields=["is_read"])

    # Project invitation notification
    if notification.project_invitation_id:
        invitation = notification.project_invitation

        if invitation.status == invitation.Status.PENDING:
            return redirect(
                "project_invitation_accept",
                token=invitation.token,
            )

        messages.info(
            request,
            "This project invitation is no longer pending.",
        )

        return redirect("project_dashboard")

    # Calendar event notification
    if notification.event_id:
        return redirect(
            "calendar_event_detail",
            event_id=notification.event_id,
        )

    return redirect("calendar_notifications")

@login_required
@require_POST
def notification_mark_all_read_view(request):

    CalendarNotification.objects.filter(
        recipient=request.user,
        is_read=False,
    ).update(is_read=True)

    messages.success(
        request,
        "All notifications marked as read."
    )

    return redirect("calendar_notifications")
