from .models import Project, ProjectMembership


def sidebar_projects(request):
    """Gives every template the current user's projects for the sidebar."""
    if not request.user.is_authenticated:
        return {}

    return {
        "sidebar_memberships": ProjectMembership.objects.filter(
            user=request.user,
            status=ProjectMembership.Status.ACTIVE,
            project__status=Project.Status.ACTIVE,
        ).select_related("project").order_by("project__name")
    }