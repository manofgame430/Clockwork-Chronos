from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from .models import *

User = get_user_model()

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

    log_project_activity(
    project=project,
    actor=user,
    action=ProjectActivity.Action.PROJECT_CREATED,
    description=f"{user.username} created the project.",
    )

    return project


@transaction.atomic
def create_project_invitation(
    *,
    project,
    inviter,
    identifier,
    role,
    request,
):
    # Verify that the inviter is an active project member.
    membership = ProjectMembership.objects.filter(
        project=project,
        user=inviter,
        status=ProjectMembership.Status.ACTIVE,
    ).select_related("role").first()

    is_owner = project.owner_id == inviter.id

    if not membership:
        raise ValidationError(
            "You are not an active member of this project."
        )

    is_administrator = membership.role.name == "Administrator"

    if not (is_owner or is_administrator):
        raise ValidationError(
            "You do not have permission to invite project members."
        )

    # Resolve usernames or email addresses.
    if "@" in identifier:
        email = identifier.strip().lower()

        invited_user = User.objects.filter(
            email__iexact=email
        ).first()

    else:
        invited_user = User.objects.filter(
            username__iexact=identifier.strip()
        ).first()

        if not invited_user:
            raise ValidationError(
                "No account was found with that username. "
                "To invite someone without an account, use their email."
            )

        email = invited_user.email.lower()

    if invited_user and invited_user.id == inviter.id:
        raise ValidationError(
            "You cannot invite yourself."
        )

    # Prevent duplicate active or suspended memberships.
    if invited_user:
        existing_membership = ProjectMembership.objects.filter(
            project=project,
            user=invited_user,
        ).first()

        if existing_membership:
            if existing_membership.status == ProjectMembership.Status.LEFT:
                # Former members are allowed to receive a new invitation.
                pass

            elif existing_membership.status == ProjectMembership.Status.ACTIVE:
                raise ValidationError(
                    "This person is already an active member of the project."
                )

            elif existing_membership.status == ProjectMembership.Status.SUSPENDED:
                raise ValidationError(
                    "This person's membership is suspended. "
                    "Reinstate them before sending another invitation."
                )

    # Check that the role belongs to this project.
    if role.project_id != project.id:
        raise ValidationError(
            "The selected role does not belong to this project."
        )

    # Enforce the administrator invitation rule.
    if role.name == "Administrator":
        if not is_owner and not project.allow_admin_invite_admins:
            raise ValidationError(
                "Only the project owner can invite administrators "
                "under the current project settings."
            )

    # Prevent duplicate pending invitations.
    pending = ProjectInvitation.objects.filter(
        project=project,
        invited_email__iexact=email,
        status=ProjectInvitation.Status.PENDING,
    ).first()

    if pending:
        if pending.is_expired():
            pending.status = ProjectInvitation.Status.EXPIRED
            pending.save(update_fields=["status"])
        else:
            raise ValidationError(
                "A pending invitation already exists for this email."
            )

    invitation = ProjectInvitation.objects.create(
        project=project,
        invited_email=email,
        invited_user=invited_user,
        role=role,
        invited_by=inviter,
    )

    invitation_url = request.build_absolute_uri(
        reverse(
            "project_invitation_accept",
            kwargs={"token": invitation.token},
        )
    )
    print("INVITATION TOKEN:", invitation.token)
    print("INVITATION URL:", invitation_url)


    send_mail(
        subject=f"Invitation to join {project.name}",
        message=(
            f"{inviter.username} has invited you to join "
            f"{project.name} as {role.name}.\n\n"
            "To review your invitation, copy the complete link below:\n\n"
            f"{invitation_url}\n\n"
            "This invitation expires in seven days."
        ),
        from_email=None,
        recipient_list=[email],
        fail_silently=False,
    )


    return invitation



@transaction.atomic
def _complete_ownership_transfer(transfer):
    project = Project.objects.select_for_update().get(
        pk=transfer.project_id
    )

    transfer = OwnershipTransfer.objects.select_for_update().get(
        pk=transfer.pk
    )

    if transfer.status != OwnershipTransfer.Status.PENDING:
        raise ValidationError("This transfer is no longer pending.")

    old_owner = project.owner

    new_owner_membership = ProjectMembership.objects.select_for_update().filter(
        project=project,
        user=transfer.proposed_owner,
        status=ProjectMembership.Status.ACTIVE,
    ).select_related("role").first()

    if not new_owner_membership:
        raise ValidationError(
            "The proposed owner must be an active project member."
        )

    administrator_role = ProjectRole.objects.get(
        project=project,
        name="Administrator",
    )

    old_owner_membership = ProjectMembership.objects.select_for_update().filter(
        project=project,
        user=old_owner,
    ).first()

    if not old_owner_membership:
        raise ValidationError("The current owner has no project membership.")

    if old_owner.id != transfer.proposed_owner_id:
        old_owner_membership.role = administrator_role
        old_owner_membership.status = ProjectMembership.Status.ACTIVE
        old_owner_membership.save(
            update_fields=["role", "status", "updated_at"]
        )

    new_owner_membership.role = administrator_role
    new_owner_membership.status = ProjectMembership.Status.ACTIVE
    new_owner_membership.save(
        update_fields=["role", "status", "updated_at"]
    )

    project.owner = transfer.proposed_owner
    project.save(update_fields=["owner", "updated_at"])

    transfer.status = OwnershipTransfer.Status.APPROVED
    transfer.resolved_at = timezone.now()
    transfer.save(update_fields=["status", "resolved_at", "updated_at"])

    return transfer


@transaction.atomic
def create_direct_ownership_transfer(*, project, current_owner, new_owner):
    project = Project.objects.select_for_update().get(pk=project.pk)

    if project.owner_id != current_owner.id:
        raise ValidationError("Only the current owner can transfer ownership.")

    if current_owner.id == new_owner.id:
        raise ValidationError("You are already the project owner.")

    target_membership = ProjectMembership.objects.filter(
        project=project,
        user=new_owner,
        status=ProjectMembership.Status.ACTIVE,
    ).first()

    if not target_membership:
        raise ValidationError(
            "The new owner must be an active project member."
        )

    transfer = OwnershipTransfer.objects.create(
        project=project,
        proposed_by=current_owner,
        proposed_owner=new_owner,
    )

    transfer = _complete_ownership_transfer(transfer)
    log_project_activity(
    project=project,
    actor=current_owner,
    action=ProjectActivity.Action.OWNERSHIP_TRANSFERRED,
    description=(
        f"{current_owner.username} transferred project ownership "
        f"to {new_owner.username}."
    ),
    )
    return transfer


@transaction.atomic
def create_ownership_transfer_proposal(*, project, proposer, new_owner):
    project = Project.objects.select_for_update().get(pk=project.pk)

    proposer_membership = ProjectMembership.objects.filter(
        project=project,
        user=proposer,
        status=ProjectMembership.Status.ACTIVE,
    ).select_related("role").first()

    if not proposer_membership or proposer_membership.role.name != "Administrator":
        raise ValidationError(
            "Only active Administrators can propose ownership transfers."
        )

    if proposer.id == new_owner.id:
        raise ValidationError("You cannot propose yourself as the new owner.")

    target_membership = ProjectMembership.objects.filter(
        project=project,
        user=new_owner,
        status=ProjectMembership.Status.ACTIVE,
    ).first()

    if not target_membership:
        raise ValidationError(
            "The proposed owner must be an active project member."
        )

    if OwnershipTransfer.objects.filter(
        project=project,
        status=OwnershipTransfer.Status.PENDING,
    ).exists():
        raise ValidationError(
            "There is already a pending ownership transfer."
        )

    transfer = OwnershipTransfer.objects.create(
        project=project,
        proposed_by=proposer,
        proposed_owner=new_owner,
    )

    eligible_memberships = ProjectMembership.objects.filter(
        project=project,
        status=ProjectMembership.Status.ACTIVE,
        role__name="Administrator",
    )

    eligible_users = list(
        eligible_memberships.values_list("user_id", flat=True)
    )

    if not eligible_users:
        raise ValidationError(
            "There are no eligible Administrators to vote on this proposal."
        )

    OwnershipTransferEligibleVoter.objects.bulk_create([
        OwnershipTransferEligibleVoter(
            transfer=transfer,
            user_id=user_id,
        )
        for user_id in eligible_users
    ])

    log_project_activity(
    project=project,
    actor=proposer,
    action=ProjectActivity.Action.OWNERSHIP_PROPOSED,
    description=(
        f"{proposer.username} proposed transferring project ownership "
        f"to {new_owner.username}."
    ),
)

    return transfer


@transaction.atomic
def cast_ownership_transfer_vote(*, transfer, voter, choice):
    transfer = OwnershipTransfer.objects.select_for_update().get(
        pk=transfer.pk
    )

    if transfer.status != OwnershipTransfer.Status.PENDING:
        raise ValidationError("This transfer is no longer pending.")

    if choice not in OwnershipTransferVote.Choice.values:
        raise ValidationError("Invalid voting choice.")

    eligible = OwnershipTransferEligibleVoter.objects.filter(
        transfer=transfer,
        user=voter,
    ).exists()

    if not eligible:
        raise ValidationError(
            "You are not eligible to vote on this transfer."
        )

    if OwnershipTransferVote.objects.filter(
        transfer=transfer,
        voter=voter,
    ).exists():
        raise ValidationError("You have already voted.")

    OwnershipTransferVote.objects.create(
        transfer=transfer,
        voter=voter,
        choice=choice,
    )

    eligible_count = OwnershipTransferEligibleVoter.objects.filter(
    transfer=transfer
    ).count()

    approval_count = OwnershipTransferVote.objects.filter(
        transfer=transfer,
        choice=OwnershipTransferVote.Choice.APPROVE,
    ).count()

    rejection_count = OwnershipTransferVote.objects.filter(
        transfer=transfer,
        choice=OwnershipTransferVote.Choice.REJECT,
    ).count()

    remaining_count = eligible_count - approval_count - rejection_count

    required_votes = (eligible_count // 2) + 1

    if approval_count >= required_votes:
        transfer = _complete_ownership_transfer(transfer)
    elif approval_count + remaining_count < required_votes:
        transfer.status = OwnershipTransfer.Status.REJECTED
        transfer.resolved_at = timezone.now()
        transfer.save(
            update_fields=["status", "resolved_at", "updated_at"]
        )

    if transfer.status == OwnershipTransfer.Status.APPROVED:
        log_project_activity(
            project=transfer.project,
            actor=voter,
            action=ProjectActivity.Action.OWNERSHIP_APPROVED,
            description=(
                f"{voter.username}'s vote approved the ownership transfer "
                f"to {transfer.proposed_owner.username}."
            ),
        )

    elif transfer.status == OwnershipTransfer.Status.REJECTED:
        log_project_activity(
            project=transfer.project,
            actor=voter,
            action=ProjectActivity.Action.OWNERSHIP_REJECTED,
            description=(
                f"{voter.username}'s vote resulted in rejection of the "
                f"ownership transfer to "
                f"{transfer.proposed_owner.username}."
            ),
        )

    return transfer

def log_project_activity(
    *,
    project,
    action,
    description,
    actor=None,
):
    from .models import ProjectActivity

    return ProjectActivity.objects.create(
        project=project,
        actor=actor,
        action=action,
        description=description,
    )