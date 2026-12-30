from django.contrib import admin
from .models import Project, ProjectRole, ProjectMembership
from .models import *

@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "owner",
        "created_by",
        "status",
        "deletion_policy",
        "created_at",
    )
    search_fields = ("name", "owner__username")
    list_filter = ("status", "deletion_policy")


@admin.register(ProjectRole)
class ProjectRoleAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "project",
        "is_system_role",
        "created_at",
    )
    search_fields = ("name", "project__name")
    list_filter = ("is_system_role",)


@admin.register(ProjectMembership)
class ProjectMembershipAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "project",
        "role",
        "status",
        "joined_at",
    )
    search_fields = (
        "user__username",
        "project__name",
    )
    list_filter = ("status", "role")


@admin.register(ProjectInvitation)
class ProjectInvitationAdmin(admin.ModelAdmin):

    list_display = (
        "invited_email",
        "project",
        "role",
        "invited_by",
        "status",
        "created_at",
        "expires_at",
    )

    search_fields = (
        "invited_email",
        "project__name",
        "invited_by__username",
    )

    list_filter = (
        "status",
        "role",
        "created_at",
    )

    readonly_fields = (
        "token",
        "created_at",
        "accepted_at",
        "expires_at",
    )
