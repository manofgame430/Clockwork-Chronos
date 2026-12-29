from django.db import transaction
from .models import Project, ProjectRole, ProjectMembership

@transaction.atomic
def create_project(*, user, name, description, deletion_policy):

    # Create the project.
    project = Project.objects.create(
        name=name,
        description=description,
        created_by=user,
        owner=user,
        deletion_policy=deletion_policy,
    )

    # Create the default project roles.
    administrator_role = ProjectRole.objects.create(
        project=project,
        name="Administrator",
        description="Manages the project and its administration.",
        is_system_role=True,
    )

    ProjectRole.objects.create(
        project=project,
        name="Developer",
        description="Works on project development and tasks.",
        is_system_role=True,
    )

    ProjectRole.objects.create(
        project=project,
        name="Client",
        description="Has access to client-facing project information.",
        is_system_role=True,
    )

    # Make the creator the initial Administrator.
    ProjectMembership.objects.create(
        project=project,
        user=user,
        role=administrator_role,
    )

    return project
