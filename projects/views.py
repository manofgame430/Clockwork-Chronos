from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from .forms import ProjectCreationForm
from .services import create_project

@login_required
def project_create_view(request):

    if request.method == "POST":
        form = ProjectCreationForm(request.POST)

        if form.is_valid():
            project = create_project(
                user=request.user,
                name=form.cleaned_data["name"],
                description=form.cleaned_data["description"],
                deletion_policy=form.cleaned_data["deletion_policy"],
            )

            messages.success(
                request,
                f"Project '{project.name}' was created successfully!"
            )

            return redirect("home")

    else:
        form = ProjectCreationForm()

    return render(
        request,
        "projects/project_create.html",
        {"form": form}
    )
