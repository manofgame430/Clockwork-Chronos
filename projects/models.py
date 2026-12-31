import uuid
from datetime import timedelta
from django.utils import timezone
from django.conf import settings
from django.db import models
from django.core.exceptions import ValidationError

class Project(models.Model):

    class DeletionPolicy(models.TextChoices):
        OWNER_ONLY = "owner_only", "Owner only"
        ADMIN_MAJORITY = "admin_majority", "Administrator majority"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        ARCHIVED = "archived", "Archived"

    name = models.CharField(max_length=150)

    description = models.TextField(blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_projects"
    )

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="owned_projects"
    )

    deletion_policy = models.CharField(
        max_length=20,
        choices=DeletionPolicy.choices,
        default=DeletionPolicy.OWNER_ONLY
    )

    allow_admin_invite_admins = models.BooleanField(
    default=False,
    verbose_name="Allow administrators to invite administrators"
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    def task_groups(self):
        groups = {}
        for task in self.tasks.prefetch_related("assignees"):
            for person in task.assignees.all():
                groups.setdefault(person, []).append(task)
        return sorted(groups.items(), key=lambda item: item[0].username)


class ProjectRole(models.Model):

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="roles"
    )

    name = models.CharField(max_length=100)

    description = models.TextField(blank=True)

    is_system_role = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "name"],
                name="unique_project_role_name"
            )
        ]

    def __str__(self):
        return f"{self.name} - {self.project.name}"


class ProjectMembership(models.Model):

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        LEFT = "left", "Left"

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="memberships"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="project_memberships"
    )

    role = models.ForeignKey(
        ProjectRole,
        on_delete=models.PROTECT,
        related_name="memberships"
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE
    )

    joined_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["joined_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "user"],
                name="unique_user_project_membership"
            )
        ]

    def clean(self):
        super().clean()

        if self.role_id and self.project_id:
            if self.role.project_id != self.project_id:
                raise ValidationError({
                    "role": "The selected role must belong to this project."
                })

    def __str__(self):
        return f"{self.user} - {self.project.name} ({self.role.name})"


def invitation_expiry():
    return timezone.now() + timedelta(days=7)


class ProjectInvitation(models.Model):

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        REVOKED = "revoked", "Revoked"
        EXPIRED = "expired", "Expired"

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="invitations"
    )

    invited_email = models.EmailField()

    invited_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="project_invitations"
    )

    role = models.ForeignKey(
        ProjectRole,
        on_delete=models.PROTECT,
        related_name="invitations"
    )

    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sent_project_invitations"
    )

    token = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )

    created_at = models.DateTimeField(auto_now_add=True)

    expires_at = models.DateTimeField(
        default=invitation_expiry
    )

    accepted_at = models.DateTimeField(
        null=True,
        blank=True
    )

    declined_reason = models.TextField(
    blank=True,
    help_text="Optional explanation provided when declining an invitation.",
    )

    class Meta:
        ordering = ["-created_at"]

    def is_expired(self):
        return timezone.now() >= self.expires_at

    def __str__(self):
        return f"{self.invited_email} - {self.project.name}"


class OwnershipTransfer(models.Model):

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="ownership_transfers",
    )

    proposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="proposed_ownership_transfers",
    )

    proposed_owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="received_ownership_transfers",
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return (
            f"Ownership transfer for {self.project.name}: "
            f"{self.proposed_owner.username} ({self.status})"
        )


class OwnershipTransferVote(models.Model):

    class Choice(models.TextChoices):
        APPROVE = "approve", "Approve"
        REJECT = "reject", "Reject"

    transfer = models.ForeignKey(
        OwnershipTransfer,
        on_delete=models.CASCADE,
        related_name="votes",
    )

    voter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ownership_transfer_votes",
    )

    choice = models.CharField(
        max_length=10,
        choices=Choice.choices,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["transfer", "voter"],
                name="unique_ownership_transfer_vote",
            )
        ]

    def __str__(self):
        return (
            f"{self.voter.username}: {self.choice} "
            f"({self.transfer.project.name})"
        )



class OwnershipTransferEligibleVoter(models.Model):

    transfer = models.ForeignKey(
        OwnershipTransfer,
        on_delete=models.CASCADE,
        related_name="eligible_voters",
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="eligible_ownership_transfers",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["transfer", "user"],
                name="unique_ownership_transfer_eligible_voter",
            )
        ]

    def __str__(self):
        return (
            f"{self.user.username} eligible to vote "
            f"on {self.transfer.project.name}"
        )


class ProjectActivity(models.Model):
    class Action(models.TextChoices):
        PROJECT_CREATED = "project_created", "Project created"
        MEMBER_JOINED = "member_joined", "Member joined"
        MEMBER_LEFT = "member_left", "Member left"
        MEMBER_REMOVED = "member_removed", "Member removed"
        INVITATION_SENT = "invitation_sent", "Invitation sent"
        INVITATION_ACCEPTED = "invitation_accepted", "Invitation accepted"
        ROLE_CHANGED = "role_changed", "Member role changed"
        OWNERSHIP_TRANSFERRED = "ownership_transferred", "Ownership transferred"
        OWNERSHIP_PROPOSED = "ownership_proposed", "Ownership transfer proposed"
        OWNERSHIP_APPROVED = "ownership_approved", "Ownership transfer approved"
        OWNERSHIP_REJECTED = "ownership_rejected", "Ownership transfer rejected"
        OWNERSHIP_CANCELLED = "ownership_cancelled", "Ownership transfer cancelled"

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="activities",
    )

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="project_activities",
    )

    action = models.CharField(
        max_length=40,
        choices=Action.choices,
    )

    description = models.CharField(max_length=255)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Project Activity"
        verbose_name_plural = "Project Activities"

    def __str__(self):
        return f"{self.project.name}: {self.get_action_display()}"

class Task(models.Model):

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"

    class Status(models.TextChoices):
        TODO = "todo", "To Do"
        IN_PROGRESS = "in_progress", "In Progress"
        DONE = "done", "Done"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    assignees = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="assigned_tasks")
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.MEDIUM)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.TODO)
    due_date = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="created_tasks")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["due_date", "created_at"]

    def __str__(self):
        return self.title