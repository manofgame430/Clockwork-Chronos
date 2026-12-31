from django import forms
from django.contrib.auth import get_user_model

from .models import *

User = get_user_model()

class ProjectCreationForm(forms.ModelForm):

    class Meta:
        model = Project
        fields = [
            "name",
            "description",
            "deletion_policy",
        ]

        widgets = {
            "name": forms.TextInput(attrs={
                "placeholder": "Enter your project name",
            }),
            "description": forms.Textarea(attrs={
                "rows": 5,
                "placeholder": "Describe what this project is about...",
            }),
            "deletion_policy": forms.Select(),
        }

class ProjectEditForm(forms.ModelForm):

    class Meta:
        model = Project
        fields = [
            "name",
            "description",
        ]

        widgets = {
            "name": forms.TextInput(attrs={
                "placeholder": "Enter your project name",
            }),
            "description": forms.Textarea(attrs={
                "rows": 5,
                "placeholder": "Describe your project...",
            }),
        }


class ProjectInvitationForm(forms.Form):

    identifier = forms.CharField(
        label="Username or email address",
        max_length=254,
        widget=forms.TextInput(attrs={
            "placeholder": "Enter a username or email address"
        })
    )

    role = forms.ModelChoiceField(
        queryset=ProjectRole.objects.none(),
        empty_label="Select a project role"
    )

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)

        if project is not None:
            self.fields["role"].queryset = (
                ProjectRole.objects.filter(project=project)
            )

    def clean_identifier(self):
        identifier = self.cleaned_data["identifier"].strip()

        if "@" in identifier:
            identifier = identifier.lower()

            if not forms.EmailField().clean(identifier):
                raise forms.ValidationError(
                    "Enter a valid email address."
                )

        return identifier

    def clean_role(self):
        role = self.cleaned_data["role"]

        if not role.is_system_role and not role.name:
            raise forms.ValidationError(
                "Please select a valid project role."
            )

        return role

class OwnershipTransferForm(forms.Form):
    new_owner = forms.ModelChoiceField(
        queryset=User.objects.none(),
        label="New project owner",
        empty_label="Select an active project member",
    )

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)

        if project is not None:
            active_member_ids = ProjectMembership.objects.filter(
                project=project,
                status=ProjectMembership.Status.ACTIVE,
            ).values_list("user_id", flat=True)

            self.fields["new_owner"].queryset = User.objects.filter(
                pk__in=active_member_ids
            ).order_by("username")

class TaskForm(forms.ModelForm):

    class Meta:
        model = Task
        fields = ["title", "description", "assignees", "priority", "due_date", "status"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "assignees": forms.CheckboxSelectMultiple,
            "due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assignees"].queryset = User.objects.filter(
            project_memberships__project=project,
            project_memberships__status=ProjectMembership.Status.ACTIVE,
        ).order_by("username")

class ProjectInvitationDeclineForm(forms.Form):
    reason = forms.CharField(
        label="Reason for declining (optional)",
        required=False,
        max_length=1000,
        widget=forms.Textarea(attrs={
            "rows": 4,
            "placeholder": (
                "Let the project owner know why you're declining..."
            ),
        }),
    )