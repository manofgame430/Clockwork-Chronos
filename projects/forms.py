from django import forms
from .models import Project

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
