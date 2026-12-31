from django.db import transaction
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from calendar_app.notifications import notify_project_invitation_sent
from django.utils import timezone
from calendar_app.models import CalendarNotification
from .forms import *
from .models import *
from .services import *



def get_ownership_transfer_page_context(
    project,
    membership,
    form=None,
):
    transfers = (
        OwnershipTransfer.objects
        .filter(project=project)
        .select_related("proposed_by", "proposed_owner")
        .order_by("-created_at")
    )

    if form is None:
        form = OwnershipTransferForm(project=project)

    eligible_transfer_ids = set(
        OwnershipTransferEligibleVoter.objects.filter(
            transfer__in=transfers,
            user=membership.user,
        ).values_list("transfer_id", flat=True)
    )

    voted_transfer_ids = set(
        OwnershipTransferVote.objects.filter(
            transfer__in=transfers,
            voter=membership.user,
        ).values_list("transfer_id", flat=True)
    )

    return {
        "project": project,
        "membership": membership,
        "transfers": transfers,
        "form": form,
        "is_owner": project.owner_id == membership.user_id,
        "is_administrator": membership.role.name == "Administrator",
        "eligible_transfer_ids": eligible_transfer_ids,
        "voted_transfer_ids": voted_transfer_ids,
    }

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

@login_required
def project_dashboard_view(request):
    memberships = (
        ProjectMembership.objects
        .filter(
            user=request.user,
            status=ProjectMembership.Status.ACTIVE,
            project__status=Project.Status.ACTIVE,
        )
        .select_related("project", "role")
        .order_by("-project__created_at")
    )

    return render(
        request,
        "projects/project_dashboard.html",
        {"memberships": memberships}
    )

@login_required
def project_detail_view(request, project_id):

    membership = get_object_or_404(
        ProjectMembership.objects.select_related(
            "project", "role"
        ),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = membership.project

    members = (
        ProjectMembership.objects
        .filter(
            project=project,
            status=ProjectMembership.Status.ACTIVE,
        )
        .select_related("user", "role")
        .order_by("role__name", "user__username")
    )

    is_owner = project.owner_id == request.user.id
    is_administrator = membership.role.name == "Administrator"

    return render(
        request,
        "projects/project_detail.html",
        {
            "project": project,
            "membership": membership,
            "members": members,
            "is_owner": is_owner,
            "is_administrator": is_administrator,
        }
    )


@login_required
def project_activity_view(request, project_id):

    membership = get_object_or_404(
        ProjectMembership.objects.select_related(
            "project", "role"
        ),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = membership.project

    activities_list = (
        ProjectActivity.objects
        .filter(project=project)
        .select_related("actor")
        .order_by("-created_at")
    )

    paginator = Paginator(activities_list, 20)

    page_number = request.GET.get("page")

    activities = paginator.get_page(page_number)

    return render(
        request,
        "projects/project_activity.html",
        {
            "project": project,
            "membership": membership,
            "activities": activities,
        }
    )

@login_required
def project_edit_view(request, project_id):

    membership = get_object_or_404(
        ProjectMembership.objects.select_related("project", "role"),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = membership.project

    is_owner = project.owner_id == request.user.id
    is_administrator = membership.role.name == "Administrator"

    if not (is_owner or is_administrator):
        messages.error(
            request,
            "You do not have permission to edit this project."
        )
        return redirect("project_detail", project_id=project.id)

    if request.method == "POST":
        form = ProjectEditForm(request.POST, instance=project)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                "Project details updated successfully."
            )

            return redirect("project_detail", project_id=project.id)

    else:
        form = ProjectEditForm(instance=project)

    return render(
        request,
        "projects/project_edit.html",
        {
            "form": form,
            "project": project,
        }
    )


@login_required
def project_invite_view(request, project_id):

    membership = get_object_or_404(
        ProjectMembership.objects.select_related("project", "role"),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = membership.project

    is_owner = project.owner_id == request.user.id
    is_administrator = membership.role.name == "Administrator"

    if not (is_owner or is_administrator):
        messages.error(
            request,
            "You cannot invite members to this project."
        )
        return redirect("project_detail", project_id=project.id)

    if request.method == "POST":
        form = ProjectInvitationForm(
            request.POST,
            project=project,
        )

        if form.is_valid():
            try:
                invitation = create_project_invitation(
                    project=project,
                    inviter=request.user,
                    identifier=form.cleaned_data["identifier"],
                    role=form.cleaned_data["role"],
                    request=request,
                )

                notify_project_invitation_sent(
                    invitation=invitation
                )

                log_project_activity(
                    project=project,
                    actor=request.user,
                    action=ProjectActivity.Action.INVITATION_SENT,
                    description=(
                        f"{request.user.username} sent an invitation to "
                        f"{invitation.invited_email}."
                    ),
                )

                messages.success(
                    request,
                    f"Invitation sent to {invitation.invited_email}."
                )

                return redirect(
                    "project_invitations",
                    project_id=project.id,
                )

            except ValidationError as error:
                form.add_error(None, error)

    else:
        form = ProjectInvitationForm(project=project)

    return render(
        request,
        "projects/project_invite.html",
        {
            "project": project,
            "form": form,
        }
    )


@login_required
def project_invitations_view(request, project_id):

    membership = get_object_or_404(
        ProjectMembership.objects.select_related("role"),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = get_object_or_404(Project, id=project_id)

    is_owner = project.owner_id == request.user.id
    is_administrator = membership.role.name == "Administrator"

    if not (is_owner or is_administrator):
        messages.error(
            request,
            "You cannot manage project invitations."
        )
        return redirect("project_detail", project_id=project.id)

    invitations = (
        ProjectInvitation.objects
        .filter(project=project)
        .select_related("role", "invited_by")
        .order_by("-created_at")
    )

    for invitation in invitations:
        if (
            invitation.status == ProjectInvitation.Status.PENDING
            and invitation.is_expired()
        ):
            invitation.status = ProjectInvitation.Status.EXPIRED
            invitation.save(update_fields=["status"])

    return render(
        request,
        "projects/project_invitations.html",
        {
            "project": project,
            "invitations": invitations,
        }
    )

@login_required
@require_POST
def project_invitation_revoke_view(request, project_id, invitation_id):
    from django.db import transaction

    membership = get_object_or_404(
        ProjectMembership.objects.select_related("project", "role"),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = membership.project

    is_owner = project.owner_id == request.user.id
    is_administrator = membership.role.name == "Administrator"

    if not (is_owner or is_administrator):
        messages.error(
            request,
            "You cannot revoke invitations for this project."
        )
        return redirect("project_detail", project_id=project.id)

    with transaction.atomic():
        invitation = get_object_or_404(
            ProjectInvitation.objects.select_for_update(),
            pk=invitation_id,
            project=project,
        )

        if invitation.status != ProjectInvitation.Status.PENDING:
            messages.error(
                request,
                "This invitation is no longer pending."
            )
            return redirect(
                "project_invitations",
                project_id=project.id,
            )

        if invitation.is_expired():
            invitation.status = ProjectInvitation.Status.EXPIRED
            invitation.save(update_fields=["status"])

            messages.warning(
                request,
                "This invitation had already expired."
            )
        else:
            invitation.status = ProjectInvitation.Status.REVOKED
            invitation.save(update_fields=["status"])

            messages.success(
                request,
                "The invitation was successfully revoked."
            )

    return redirect(
        "project_invitations",
        project_id=project.id,
    )

@login_required
@require_POST
def project_invitation_resend_view(request, project_id, invitation_id):
    from django.db import transaction
    from django.core.mail import send_mail
    from django.urls import reverse
    from datetime import timedelta
    import uuid

    membership = get_object_or_404(
        ProjectMembership.objects.select_related("project", "role"),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = membership.project

    is_owner = project.owner_id == request.user.id
    is_administrator = membership.role.name == "Administrator"

    if not (is_owner or is_administrator):
        messages.error(
            request,
            "You cannot resend project invitations."
        )
        return redirect("project_detail", project_id=project.id)

    with transaction.atomic():
        invitation = get_object_or_404(
            ProjectInvitation.objects.select_for_update(),
            pk=invitation_id,
            project=project,
        )

        if invitation.status not in (
            ProjectInvitation.Status.PENDING,
            ProjectInvitation.Status.EXPIRED,
        ):
            messages.error(
                request,
                "This invitation cannot be resent."
            )
            return redirect(
                "project_invitations",
                project_id=project.id,
            )

        if invitation.status == ProjectInvitation.Status.EXPIRED:
            invitation.token = uuid.uuid4()
            invitation.status = ProjectInvitation.Status.PENDING
            invitation.expires_at = (
                timezone.now() + timedelta(days=7)
            )
            invitation.save(
                update_fields=["token", "status", "expires_at"]
            )

        invitation_url = request.build_absolute_uri(
            reverse(
                "project_invitation_accept",
                kwargs={"token": invitation.token},
            )
        )

        transaction.on_commit(
            lambda: send_mail(
                subject=f"Invitation to join {project.name}",
                message=(
                    f"{request.user.username} has invited you to join "
                    f"{project.name} as {invitation.role.name}.\n\n"
                    f"To review your invitation, visit:\n"
                    f"{invitation_url}\n\n"
                    "This invitation expires in seven days."
                ),
                from_email=None,
                recipient_list=[invitation.invited_email],
                fail_silently=False,
            )
        )

    messages.success(
        request,
        f"Invitation resent to {invitation.invited_email}."
    )

    return redirect(
        "project_invitations",
        project_id=project.id,
    )

@login_required
def project_invitation_accept_view(request, token):
    from django.shortcuts import get_object_or_404
    from django.contrib import messages
    from django.db import transaction
    from django.utils import timezone
    from .models import ProjectInvitation, ProjectMembership

    invitation = get_object_or_404(
        ProjectInvitation,
        token=token
    )

    if invitation.status != ProjectInvitation.Status.PENDING:
        messages.error(request, "This invitation is no longer pending.")
        return redirect("project_dashboard")

    if invitation.is_expired():
        invitation.status = ProjectInvitation.Status.EXPIRED
        invitation.save(update_fields=["status"])
        messages.error(request, "This invitation has expired.")
        return redirect("project_dashboard")

    if invitation.project.status != invitation.project.Status.ACTIVE:
        messages.error(request, "This project is not active.")
        return redirect("project_dashboard")

    if (
        invitation.invited_user_id
        and invitation.invited_user_id != request.user.id
    ):
        messages.error(request, "This invitation belongs to another user.")
        return redirect("project_dashboard")

    if invitation.invited_email.lower() != request.user.email.lower():
        messages.error(
            request,
            "You must log in using the email address that received this invitation."
        )
        return redirect("project_dashboard")

    if request.method == "POST":
        with transaction.atomic():
            invitation = ProjectInvitation.objects.select_for_update().get(
                pk=invitation.pk
            )

            if invitation.status != ProjectInvitation.Status.PENDING:
                messages.error(request, "This invitation is no longer available.")
                return redirect("project_dashboard")

            if invitation.is_expired():
                invitation.status = ProjectInvitation.Status.EXPIRED
                invitation.save(update_fields=["status"])
                messages.error(request, "This invitation has expired.")
                return redirect("project_dashboard")

            membership, created = ProjectMembership.objects.get_or_create(
                project=invitation.project,
                user=request.user,
                defaults={"role": invitation.role}
            )

            if not created:

                # A former member is allowed to rejoin.
                if membership.status == ProjectMembership.Status.LEFT:

                    membership.role = invitation.role
                    membership.status = ProjectMembership.Status.ACTIVE

                    membership.save(
                        update_fields=["role", "status", "updated_at"]
                    )

                else:
                    messages.error(
                        request,
                        "You already have a membership in this project. "
                        "If your membership is suspended, contact a project administrator."
                    )

                    return redirect("project_dashboard")

            invitation.status = ProjectInvitation.Status.ACCEPTED
            invitation.accepted_at = timezone.now()
            invitation.save(update_fields=["status", "accepted_at"])

            CalendarNotification.objects.filter(
                project_invitation=invitation,
                recipient=request.user,
                notification_type=(
                    CalendarNotification.NotificationType.PROJECT_INVITED
                ),
                is_read=False,
            ).update(is_read=True)

            log_project_activity(
                project=invitation.project,
                actor=request.user,
                action=ProjectActivity.Action.MEMBER_JOINED,
                description=(
                    f"{request.user.username} joined the project "
                    f"through an invitation."
                ),
            )

            from calendar_app.notifications import (
                notify_project_invitation_accepted,
            )

            notify_project_invitation_accepted(
                project=invitation.project,
                actor=request.user,
                inviter=invitation.invited_by,
            )

        messages.success(request, "You have joined the project!")
        return redirect(
            "project_detail",
            project_id=invitation.project_id
        )

    return render(
        request,
        "projects/project_invitation_accept.html",
        {"invitation": invitation}
    )



@login_required
@require_POST
def project_invitation_decline_view(request, token):
    from django.db import transaction
    from django.utils import timezone

    from .models import ProjectInvitation
    from .forms import ProjectInvitationDeclineForm

    from calendar_app.notifications import (
        notify_project_invitation_declined,
    )

    invitation = get_object_or_404(
        ProjectInvitation,
        token=token,
    )

    if invitation.status != ProjectInvitation.Status.PENDING:
        messages.error(
            request,
            "This invitation is no longer pending.",
        )
        return redirect("project_dashboard")

    if invitation.is_expired():
        invitation.status = ProjectInvitation.Status.EXPIRED
        invitation.save(update_fields=["status"])

        messages.error(request, "This invitation has expired.")
        return redirect("project_dashboard")

    if (
        invitation.invited_user_id
        and invitation.invited_user_id != request.user.id
    ):
        messages.error(
            request,
            "This invitation belongs to another user.",
        )
        return redirect("project_dashboard")

    if invitation.invited_email.lower() != request.user.email.lower():
        messages.error(
            request,
            "This invitation belongs to another email address.",
        )
        return redirect("project_dashboard")

    form = ProjectInvitationDeclineForm(request.POST)

    if not form.is_valid():
        return render(
            request,
            "projects/project_invitation_accept.html",
            {
                "invitation": invitation,
                "decline_form": form,
            },
        )

    reason = form.cleaned_data["reason"].strip()

    with transaction.atomic():
        invitation = ProjectInvitation.objects.select_for_update().get(
            pk=invitation.pk,
        )

        if invitation.status != ProjectInvitation.Status.PENDING:
            messages.error(
                request,
                "This invitation is no longer pending.",
            )
            return redirect("project_dashboard")

        if invitation.is_expired():
            invitation.status = ProjectInvitation.Status.EXPIRED
            invitation.save(update_fields=["status"])

            messages.error(request, "This invitation has expired.")
            return redirect("project_dashboard")

        invitation.status = ProjectInvitation.Status.DECLINED
        invitation.declined_reason = reason

        invitation.save(
            update_fields=["status", "declined_reason"],
        )

        CalendarNotification.objects.filter(
            project_invitation=invitation,
            recipient=request.user,
            notification_type=(
                CalendarNotification.NotificationType.PROJECT_INVITED
            ),
            is_read=False,
        ).update(is_read=True)

        notify_project_invitation_declined(
            invitation=invitation,
            actor=request.user,
            reason=reason,
        )

    messages.success(
        request,
        "You declined the project invitation.",
    )

    return redirect("project_dashboard")



@login_required
def project_memberships_view(request, project_id):
    membership = get_object_or_404(
        ProjectMembership.objects.select_related("project", "role"),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = membership.project

    is_owner = project.owner_id == request.user.id
    is_administrator = membership.role.name == "Administrator"

    if not (is_owner or is_administrator):
        messages.error(
            request,
            "You do not have permission to manage project memberships."
        )
        return redirect("project_detail", project_id=project.id)

    members = (
        ProjectMembership.objects
        .filter(project=project)
        .select_related("user", "role")
        .order_by("role__name", "user__username")
    )

    return render(
        request,
        "projects/project_memberships.html",
        {
            "project": project,
            "members": members,
            "roles": project.roles.all(),
            "is_owner": is_owner,
            "is_administrator": is_administrator,
        }
    )


@login_required
@require_POST
def project_member_role_change_view(request, project_id, membership_id):
    from django.db import transaction

    # Confirm that the person making the change is an active
    # project owner or administrator.
    actor_membership = get_object_or_404(
        ProjectMembership.objects.select_related("project", "role"),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = actor_membership.project

    is_owner = project.owner_id == request.user.id
    is_administrator = actor_membership.role.name == "Administrator"

    if not (is_owner or is_administrator):
        messages.error(
            request,
            "You do not have permission to change member roles."
        )
        return redirect("project_detail", project_id=project.id)

    with transaction.atomic():
        target_membership = get_object_or_404(
            ProjectMembership.objects.select_for_update().select_related(
                "user", "role"
            ),
            pk=membership_id,
            project=project,
        )

        # Protect the project owner's membership.
        if target_membership.user_id == project.owner_id:
            messages.error(
                request,
                "The project owner's role cannot be changed here."
            )
            return redirect(
                "project_memberships",
                project_id=project.id
            )

        # Only active members can have their roles changed.
        if target_membership.status != ProjectMembership.Status.ACTIVE:
            messages.error(
                request,
                "Only active members can have their roles changed."
            )
            return redirect(
                "project_memberships",
                project_id=project.id
            )

        role_id = request.POST.get("role_id")

        new_role = get_object_or_404(
            ProjectRole,
            pk=role_id,
            project=project,
        )

        target_is_administrator = (
            target_membership.role.name == "Administrator"
        )
        new_role_is_administrator = (
            new_role.name == "Administrator"
        )

        # Administrators cannot promote someone to Administrator
        # or change the role of an existing Administrator.
        if not is_owner and (
            target_is_administrator or new_role_is_administrator
        ):
            messages.error(
                request,
                "Only the project owner can change administrator roles."
            )
            return redirect(
                "project_memberships",
                project_id=project.id
            )

        if target_membership.role_id == new_role.id:
            messages.info(
                request,
                "That member already has the selected role."
            )
        else:
            old_role_name = target_membership.role.name
            target_membership.role = new_role
            target_membership.save(update_fields=["role"])

            log_project_activity(
                project=project,
                actor=request.user,
                action=ProjectActivity.Action.ROLE_CHANGED,
                description=(
                    f"{request.user.username} changed "
                    f"{target_membership.user.username}'s role "
                    f"from {old_role_name} to {new_role.name}."
                ),
            )

            messages.success(
                request,
                f"{target_membership.user.username}'s role was changed "
                f"from {old_role_name} to {new_role.name}."
            )

    return redirect(
        "project_memberships",
        project_id=project.id
    )


@login_required
@require_POST
def project_member_status_change_view(
    request, project_id, membership_id, action
):

    # Confirm that the person making the change is an active
    # project owner or administrator.
    actor_membership = get_object_or_404(
        ProjectMembership.objects.select_related("project", "role"),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = actor_membership.project

    is_owner = project.owner_id == request.user.id
    is_administrator = actor_membership.role.name == "Administrator"

    if not (is_owner or is_administrator):
        messages.error(
            request,
            "You do not have permission to manage project members."
        )
        return redirect("project_detail", project_id=project.id)

    if action not in ("suspend", "reinstate"):
        messages.error(request, "Invalid membership action.")
        return redirect(
            "project_memberships",
            project_id=project.id
        )

    with transaction.atomic():
        target_membership = get_object_or_404(
            ProjectMembership.objects.select_for_update().select_related(
                "user", "role"
            ),
            pk=membership_id,
            project=project,
        )

        # The project owner cannot be suspended or reinstated here.
        if target_membership.user_id == project.owner_id:
            messages.error(
                request,
                "The project owner's membership cannot be changed here."
            )
            return redirect(
                "project_memberships",
                project_id=project.id
            )

        # Only the project owner can manage another administrator.
        if (
            not is_owner
            and target_membership.role.name == "Administrator"
        ):
            messages.error(
                request,
                "Only the project owner can suspend or reinstate an administrator."
            )
            return redirect(
                "project_memberships",
                project_id=project.id
            )

        if action == "suspend":
            if target_membership.status != ProjectMembership.Status.ACTIVE:
                messages.error(
                    request,
                    "Only active members can be suspended."
                )
            else:
                target_membership.status = (
                    ProjectMembership.Status.SUSPENDED
                )
                target_membership.save(update_fields=["status"])

                messages.success(
                    request,
                    f"{target_membership.user.username} was suspended "
                    f"from the project."
                )

        elif action == "reinstate":
            if target_membership.status != ProjectMembership.Status.SUSPENDED:
                messages.error(
                    request,
                    "Only suspended members can be reinstated."
                )
            else:
                target_membership.status = (
                    ProjectMembership.Status.ACTIVE
                )
                target_membership.save(update_fields=["status"])

                messages.success(
                    request,
                    f"{target_membership.user.username} was reinstated "
                    f"to the project."
                )

    return redirect(
        "project_memberships",
        project_id=project.id
    )


@login_required
@require_POST
def project_member_remove_view(request, project_id, membership_id):
    from django.db import transaction

    actor_membership = get_object_or_404(
        ProjectMembership.objects.select_related("project", "role"),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = actor_membership.project

    is_owner = project.owner_id == request.user.id
    is_administrator = actor_membership.role.name == "Administrator"

    if not (is_owner or is_administrator):
        messages.error(
            request,
            "You do not have permission to remove project members."
        )
        return redirect("project_detail", project_id=project.id)

    with transaction.atomic():
        target_membership = get_object_or_404(
            ProjectMembership.objects.select_for_update().select_related(
                "user", "role"
            ),
            pk=membership_id,
            project=project,
        )

        # Protect the project owner.
        if target_membership.user_id == project.owner_id:
            messages.error(
                request,
                "The project owner cannot be removed through membership management."
            )
            return redirect(
                "project_memberships",
                project_id=project.id
            )

        # Only the owner can remove another administrator.
        if (
            not is_owner
            and target_membership.role.name == "Administrator"
        ):
            messages.error(
                request,
                "Only the project owner can remove another administrator."
            )
            return redirect(
                "project_memberships",
                project_id=project.id
            )

        if target_membership.status == ProjectMembership.Status.LEFT:
            messages.warning(
                request,
                "This member has already left the project."
            )
        else:
            target_membership.status = ProjectMembership.Status.LEFT
            target_membership.save(update_fields=["status"])

            log_project_activity(
                project=project,
                actor=request.user,
                action=ProjectActivity.Action.MEMBER_REMOVED,
                description=(
                    f"{request.user.username} removed "
                    f"{target_membership.user.username} from the project."
                ),
            )

            messages.success(
                request,
                f"{target_membership.user.username} has been removed "
                f"from the project."
            )

    return redirect(
        "project_memberships",
        project_id=project.id
    )


@login_required
@require_POST
def project_leave_view(request, project_id):

    membership = get_object_or_404(
        ProjectMembership.objects.select_related("project", "role"),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = membership.project

    # The owner must transfer ownership before leaving.
    if project.owner_id == request.user.id:
        messages.error(
            request,
            "You cannot leave this project while you are its owner. "
            "Transfer ownership first."
        )
        return redirect("project_detail", project_id=project.id)

    with transaction.atomic():
        membership = get_object_or_404(
            ProjectMembership.objects.select_for_update(),
            pk=membership.pk,
            project=project,
            user=request.user,
            status=ProjectMembership.Status.ACTIVE,
        )

        membership.status = ProjectMembership.Status.LEFT
        membership.save(update_fields=["status"])

        log_project_activity(
            project=project,
            actor=request.user,
            action=ProjectActivity.Action.MEMBER_LEFT,
            description=(
                f"{request.user.username} left the project."
            ),
        )

    messages.success(
        request,
        f"You have successfully left {project.name}."
    )

    return redirect("project_dashboard")

@login_required
def project_ownership_transfers_view(request, project_id):
    membership = get_object_or_404(
        ProjectMembership.objects.select_related("project", "role"),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = membership.project

    transfers = (
        OwnershipTransfer.objects
        .filter(project=project)
        .select_related("proposed_by", "proposed_owner")
        .prefetch_related("votes")
        .order_by("-created_at")
    )

    form = OwnershipTransferForm(project=project)

    return render(
        request,
        "projects/project_ownership_transfers.html",
        get_ownership_transfer_page_context(
            project,
            membership,
        ),
    )


@login_required
@require_POST
def project_direct_ownership_transfer_view(request, project_id):
    membership = get_object_or_404(
        ProjectMembership.objects.select_related("project", "role"),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = membership.project

    if project.owner_id != request.user.id:
        messages.error(
            request,
            "Only the current project owner can transfer ownership directly.",
        )
        return redirect("project_ownership_transfers", project_id=project.id)

    form = OwnershipTransferForm(request.POST, project=project)

    if form.is_valid():
        try:
            create_direct_ownership_transfer(
                project=project,
                current_owner=request.user,
                new_owner=form.cleaned_data["new_owner"],
            )

            messages.success(
                request,
                "Project ownership was transferred successfully.",
            )

            return redirect("project_detail", project_id=project.id)

        except ValidationError as error:
            form.add_error(None, error)

    return render(
        request,
        "projects/project_ownership_transfers.html",
        get_ownership_transfer_page_context(
            project,
            membership,
            form,
        )
    )


@login_required
@require_POST
def project_propose_ownership_transfer_view(request, project_id):
    membership = get_object_or_404(
        ProjectMembership.objects.select_related("project", "role"),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = membership.project

    if membership.role.name != "Administrator":
        messages.error(
            request,
            "Only active Administrators can propose ownership transfers.",
        )
        return redirect("project_ownership_transfers", project_id=project.id)

    form = OwnershipTransferForm(request.POST, project=project)

    if form.is_valid():
        try:
            create_ownership_transfer_proposal(
                project=project,
                proposer=request.user,
                new_owner=form.cleaned_data["new_owner"],
            )

            messages.success(
                request,
                "Your ownership transfer proposal was submitted.",
            )

            return redirect(
                "project_ownership_transfers",
                project_id=project.id,
            )

        except ValidationError as error:
            form.add_error(None, error)

    transfers = (
        OwnershipTransfer.objects
        .filter(project=project)
        .select_related("proposed_by", "proposed_owner")
        .prefetch_related("votes")
        .order_by("-created_at")
    )

    return render(
        request,
        "projects/project_ownership_transfers.html",
        get_ownership_transfer_page_context(
            project,
            membership,
            form,
        ),
    )


@login_required
@require_POST
def project_ownership_transfer_vote_view(
    request, project_id, transfer_id
):
    membership = get_object_or_404(
        ProjectMembership.objects.select_related("project", "role"),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = membership.project

    if membership.role.name != "Administrator":
        messages.error(
            request,
            "Only active Administrators can vote on ownership proposals.",
        )
        return redirect("project_ownership_transfers", project_id=project.id)

    transfer = get_object_or_404(
        OwnershipTransfer,
        pk=transfer_id,
        project=project,
    )

    choice = request.POST.get("choice")

    try:
        cast_ownership_transfer_vote(
            transfer=transfer,
            voter=request.user,
            choice=choice,
        )

        messages.success(request, "Your vote was recorded.")

    except ValidationError as error:
        messages.error(request, " ".join(error.messages))

    return redirect(
        "project_ownership_transfers",
        project_id=project.id,
    )


@login_required
@require_POST
def project_ownership_transfer_cancel_view(
    request, project_id, transfer_id
):
    membership = get_object_or_404(
        ProjectMembership.objects.select_related("project", "role"),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )

    project = membership.project

    transfer = get_object_or_404(
        OwnershipTransfer,
        pk=transfer_id,
        project=project,
    )

    if transfer.proposed_by_id != request.user.id:
        messages.error(
            request,
            "Only the person who proposed this transfer can cancel it.",
        )
        return redirect("project_ownership_transfers", project_id=project.id)

    if transfer.status != OwnershipTransfer.Status.PENDING:
        messages.error(
            request,
            "Only pending ownership proposals can be cancelled.",
        )
        return redirect("project_ownership_transfers", project_id=project.id)

    transfer.status = OwnershipTransfer.Status.CANCELLED
    transfer.resolved_at = timezone.now()
    transfer.save(
        update_fields=["status", "resolved_at", "updated_at"]
    )

    log_project_activity(
        project=project,
        actor=request.user,
        action=ProjectActivity.Action.OWNERSHIP_CANCELLED,
        description=(
            f"{request.user.username} cancelled the ownership transfer "
            f"to {transfer.proposed_owner.username}."
        ),
    )

    messages.success(request, "The ownership proposal was cancelled.")

    return redirect(
        "project_ownership_transfers",
        project_id=project.id,
    )

def get_task_access(request, project_id):
    membership = get_object_or_404(
        ProjectMembership.objects.select_related("project", "role"),
        project_id=project_id,
        user=request.user,
        status=ProjectMembership.Status.ACTIVE,
        project__status=Project.Status.ACTIVE,
    )
    project = membership.project
    can_manage = (
        project.owner_id == request.user.id
        or membership.role.name == "Administrator"
    )
    return project, can_manage


@login_required
def task_form_view(request, project_id, task_id=None):
    project, can_manage = get_task_access(request, project_id)

    if not can_manage:
        messages.error(request, "Only the owner or an administrator can manage tasks.")
        return redirect("project_dashboard")

    if task_id:
        task = get_object_or_404(Task, pk=task_id, project=project)
    else:
        task = Task(project=project, created_by=request.user)

    form = TaskForm(request.POST or None, instance=task, project=project)

    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Task saved.")
        return redirect("project_dashboard")

    return render(request, "projects/task_form.html",
                  {"form": form, "project": project, "task": task})


@login_required
@require_POST
def task_status_view(request, project_id, task_id):
    project, can_manage = get_task_access(request, project_id)
    task = get_object_or_404(Task, pk=task_id, project=project)
    status = request.POST.get("status")

    if not (can_manage or task.assignees.filter(pk=request.user.pk).exists()):
        messages.error(request, "Only people assigned to this task can update it.")
    elif status in Task.Status.values:
        task.status = status
        task.save(update_fields=["status"])
        messages.success(request, "Task updated.")

    return redirect(request.META.get("HTTP_REFERER") or "project_dashboard")


@login_required
@require_POST
def task_delete_view(request, project_id, task_id):
    project, can_manage = get_task_access(request, project_id)

    if can_manage:
        get_object_or_404(Task, pk=task_id, project=project).delete()
        messages.success(request, "Task deleted.")
    else:
        messages.error(request, "Only the owner or an administrator can delete tasks.")

    return redirect(request.META.get("HTTP_REFERER") or "project_dashboard")