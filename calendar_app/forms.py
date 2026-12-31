from django import forms
from django.contrib.auth import get_user_model

from projects.models import Project, ProjectMembership, Task
from .models import CalendarEvent


User = get_user_model()


class CalendarEventForm(forms.ModelForm):

    class Meta:
        model = CalendarEvent
        fields = [
            "title",
            "description",
            "start",
            "end",
            "event_type",
            "project",
            "task",
            "participants",
        ]

        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "start": forms.DateTimeInput(
                attrs={"type": "datetime-local"},
                format="%Y-%m-%dT%H:%M",
            ),
            "end": forms.DateTimeInput(
                attrs={"type": "datetime-local"},
                format="%Y-%m-%dT%H:%M",
            ),
            "participants": forms.SelectMultiple(),
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)

        self.user = user

        self.fields["start"].input_formats = ["%Y-%m-%dT%H:%M"]
        self.fields["end"].input_formats = ["%Y-%m-%dT%H:%M"]

        # Projects where the current user is an active member.
        self.project_ids = list(
            ProjectMembership.objects.filter(
                user=user,
                status=ProjectMembership.Status.ACTIVE,
                project__status=Project.Status.ACTIVE,
            ).values_list("project_id", flat=True)
        )

        self.fields["project"].queryset = (
            Project.objects.filter(
                id__in=self.project_ids,
                status=Project.Status.ACTIVE,
            ).order_by("name")
        )

        self.fields["task"].queryset = (
            Task.objects.filter(
                project_id__in=self.project_ids,
            ).select_related("project")
        )

        # Determine which project is currently selected.
        selected_project_id = None

        if self.is_bound:
            selected_project_id = self.data.get(
                self.add_prefix("project")
            )
        elif self.instance and self.instance.pk:
            selected_project_id = self.instance.project_id

        # Start with active members of all accessible projects.
        participant_memberships = ProjectMembership.objects.filter(
            project_id__in=self.project_ids,
            status=ProjectMembership.Status.ACTIVE,
            project__status=Project.Status.ACTIVE,
        )

        # If a valid project is selected, restrict participants to it.
        if selected_project_id:
            try:
                selected_project_id = int(selected_project_id)
            except (TypeError, ValueError):
                selected_project_id = None

            if selected_project_id in self.project_ids:
                participant_memberships = participant_memberships.filter(
                    project_id=selected_project_id
                )

        participant_ids = participant_memberships.values_list(
            "user_id",
            flat=True,
        ).distinct()

        self.fields["participants"].queryset = (
            User.objects.filter(
                id__in=participant_ids
            ).order_by("username")
        )

        self.fields["project"].required = False
        self.fields["task"].required = False
        self.fields["participants"].required = False

    def clean(self):
        cleaned_data = super().clean()

        start = cleaned_data.get("start")
        end = cleaned_data.get("end")
        project = cleaned_data.get("project")
        task = cleaned_data.get("task")
        participants = cleaned_data.get("participants")

        if start and end and end <= start:
            self.add_error(
                "end",
                "The event must end after it starts."
            )

        if task and not project:
            self.add_error(
                "project",
                "Select a project when associating a task."
            )

        if task and project and task.project_id != project.id:
            self.add_error(
                "task",
                "The selected task must belong to the selected project."
            )

        if participants and not project:
            self.add_error(
                "project",
                "Select a project before inviting participants."
            )

        if project and participants:
            active_member_ids = set(
                ProjectMembership.objects.filter(
                    project=project,
                    status=ProjectMembership.Status.ACTIVE,
                    project__status=Project.Status.ACTIVE,
                ).values_list("user_id", flat=True)
            )

            for participant in participants:
                if participant.pk not in active_member_ids:
                    self.add_error(
                        "participants",
                        "Every participant must be an active member "
                        "of the selected project."
                    )
                    break

        return cleaned_data
