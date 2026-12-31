from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import override_settings
from django.urls import reverse

from .models import (
    ProjectMembership,
    ProjectRole,
    ProjectInvitation,
    OwnershipTransfer,
    OwnershipTransferVote,
    OwnershipTransferEligibleVoter,
)
from .services import (
    create_project,
    create_direct_ownership_transfer,
    create_ownership_transfer_proposal,
    cast_ownership_transfer_vote,
)

User = get_user_model()


class OwnershipTransferTests(TestCase):

    def setUp(self):
        # Create users.
        self.owner = User.objects.create_user(
            username="owner",
            email="owner@example.com",
            password="testpassword123",
        )

        self.admin_one = User.objects.create_user(
            username="admin_one",
            email="admin1@example.com",
            password="testpassword123",
        )

        self.admin_two = User.objects.create_user(
            username="admin_two",
            email="admin2@example.com",
            password="testpassword123",
        )

        self.developer = User.objects.create_user(
            username="developer",
            email="developer@example.com",
            password="testpassword123",
        )

        # Create a project using your existing service.
        self.project = create_project(
            user=self.owner,
            name="Ownership Test Project",
            description="A project for automated testing.",
            deletion_policy="owner_only",
        )

        self.admin_role = ProjectRole.objects.get(
            project=self.project,
            name="Administrator",
        )

        self.developer_role = ProjectRole.objects.get(
            project=self.project,
            name="Developer",
        )

        # Add two more Administrators.
        self.admin_one_membership = ProjectMembership.objects.create(
            project=self.project,
            user=self.admin_one,
            role=self.admin_role,
        )

        self.admin_two_membership = ProjectMembership.objects.create(
            project=self.project,
            user=self.admin_two,
            role=self.admin_role,
        )

        # Add a Developer.
        self.developer_membership = ProjectMembership.objects.create(
            project=self.project,
            user=self.developer,
            role=self.developer_role,
        )

    def test_direct_transfer_changes_owner(self):
        transfer = create_direct_ownership_transfer(
            project=self.project,
            current_owner=self.owner,
            new_owner=self.developer,
        )

        self.project.refresh_from_db()

        old_owner_membership = ProjectMembership.objects.get(
            project=self.project,
            user=self.owner,
        )

        new_owner_membership = ProjectMembership.objects.get(
            project=self.project,
            user=self.developer,
        )

        self.assertEqual(self.project.owner, self.developer)

        self.assertEqual(
            old_owner_membership.role.name,
            "Administrator",
        )

        self.assertEqual(
            new_owner_membership.role.name,
            "Administrator",
        )

        self.assertEqual(
            old_owner_membership.status,
            ProjectMembership.Status.ACTIVE,
        )

        self.assertEqual(
            new_owner_membership.status,
            ProjectMembership.Status.ACTIVE,
        )

        self.assertEqual(
            transfer.status,
            OwnershipTransfer.Status.APPROVED,
        )

    @override_settings(
        MAILERS={
            "default": {
                "BACKEND": "django.core.mail.backends.locmem.EmailBackend",
                "OPTIONS": {},
            },
        }
    )
    def test_new_owner_can_invite_members_after_transfer(self):
        create_direct_ownership_transfer(
            project=self.project,
            current_owner=self.owner,
            new_owner=self.developer,
        )
        self.client.force_login(self.developer)

        response = self.client.post(
            reverse("project_invite", args=[self.project.id]),
            {
                "identifier": "invitee@example.com",
                "role": self.developer_role.id,
            },
        )

        self.assertEqual(response.status_code, 302)
        invitation = ProjectInvitation.objects.get(
            project=self.project,
            invited_email="invitee@example.com",
        )
        self.assertEqual(invitation.invited_by, self.developer)

    def test_proposal_records_all_eligible_administrators(self):
        transfer = create_ownership_transfer_proposal(
            project=self.project,
            proposer=self.admin_one,
            new_owner=self.developer,
        )

        eligible_users = set(
            OwnershipTransferEligibleVoter.objects.filter(
                transfer=transfer
            ).values_list("user_id", flat=True)
        )

        self.assertEqual(
            eligible_users,
            {
                self.owner.id,
                self.admin_one.id,
                self.admin_two.id,
            },
        )

    def test_strict_majority_approves_proposal(self):
        transfer = create_ownership_transfer_proposal(
            project=self.project,
            proposer=self.admin_one,
            new_owner=self.developer,
        )

        cast_ownership_transfer_vote(
            transfer=transfer,
            voter=self.admin_one,
            choice=OwnershipTransferVote.Choice.APPROVE,
        )

        transfer.refresh_from_db()

        self.assertEqual(
            transfer.status,
            OwnershipTransfer.Status.PENDING,
        )

        cast_ownership_transfer_vote(
            transfer=transfer,
            voter=self.admin_two,
            choice=OwnershipTransferVote.Choice.APPROVE,
        )

        transfer.refresh_from_db()
        self.project.refresh_from_db()

        self.assertEqual(
            transfer.status,
            OwnershipTransfer.Status.APPROVED,
        )

        self.assertEqual(self.project.owner, self.developer)

    def test_proposal_is_rejected_when_majority_becomes_impossible(self):
        transfer = create_ownership_transfer_proposal(
            project=self.project,
            proposer=self.admin_one,
            new_owner=self.developer,
        )

        cast_ownership_transfer_vote(
            transfer=transfer,
            voter=self.admin_one,
            choice=OwnershipTransferVote.Choice.REJECT,
        )

        transfer.refresh_from_db()

        self.assertEqual(
            transfer.status,
            OwnershipTransfer.Status.PENDING,
        )

        cast_ownership_transfer_vote(
            transfer=transfer,
            voter=self.admin_two,
            choice=OwnershipTransferVote.Choice.REJECT,
        )

        transfer.refresh_from_db()
        self.project.refresh_from_db()

        self.assertEqual(
            transfer.status,
            OwnershipTransfer.Status.REJECTED,
        )

        self.assertEqual(self.project.owner, self.owner)

    def test_ineligible_user_cannot_vote(self):
        transfer = create_ownership_transfer_proposal(
            project=self.project,
            proposer=self.admin_one,
            new_owner=self.developer,
        )

        with self.assertRaises(ValidationError):
            cast_ownership_transfer_vote(
                transfer=transfer,
                voter=self.developer,
                choice=OwnershipTransferVote.Choice.APPROVE,
            )

        self.assertEqual(
            OwnershipTransferVote.objects.filter(
                transfer=transfer
            ).count(),
            0,
        )

    def test_administrator_cannot_vote_twice(self):
        transfer = create_ownership_transfer_proposal(
            project=self.project,
            proposer=self.admin_one,
            new_owner=self.developer,
        )

        cast_ownership_transfer_vote(
            transfer=transfer,
            voter=self.admin_one,
            choice=OwnershipTransferVote.Choice.APPROVE,
        )

        with self.assertRaises(ValidationError):
            cast_ownership_transfer_vote(
                transfer=transfer,
                voter=self.admin_one,
                choice=OwnershipTransferVote.Choice.REJECT,
            )

        self.assertEqual(
            OwnershipTransferVote.objects.filter(
                transfer=transfer,
                voter=self.admin_one,
            ).count(),
            1,
        )

    def test_suspended_member_cannot_receive_ownership(self):
        self.developer_membership.status = (
            ProjectMembership.Status.SUSPENDED
        )
        self.developer_membership.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            create_direct_ownership_transfer(
                project=self.project,
                current_owner=self.owner,
                new_owner=self.developer,
            )

        self.assertEqual(self.project.owner, self.owner)

    def test_suspended_member_cannot_be_proposed_as_owner(self):
        self.developer_membership.status = (
            ProjectMembership.Status.SUSPENDED
        )
        self.developer_membership.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            create_ownership_transfer_proposal(
                project=self.project,
                proposer=self.admin_one,
                new_owner=self.developer,
            )

# class OwnershipTransferViewTests(TestCase):

#     def setUp(self):
#         self.owner = User.objects.create_user(
#             username="view_owner",
#             email="viewowner@example.com",
#             password="testpassword123",
#         )

#         self.admin = User.objects.create_user(
#             username="view_admin",
#             email="viewadmin@example.com",
#             password="testpassword123",
#         )

#         self.developer = User.objects.create_user(
#             username="view_developer",
#             email="viewdeveloper@example.com",
#             password="testpassword123",
#         )

#         self.project = create_project(
#             user=self.owner,
#             name="View Test Project",
#             description="A project for view testing.",
#             deletion_policy="owner_only",
#         )

#         self.admin_role = ProjectRole.objects.get(
#             project=self.project,
#             name="Administrator",
#         )

#         self.developer_role = ProjectRole.objects.get(
#             project=self.project,
#             name="Developer",
#         )

#         self.admin_membership = ProjectMembership.objects.create(
#             project=self.project,
#             user=self.admin,
#             role=self.admin_role,
#         )

#         self.developer_membership = ProjectMembership.objects.create(
#             project=self.project,
#             user=self.developer,
#             role=self.developer_role,
#         )

#     def test_active_members_can_view_ownership_transfer_page(self):
#         url = reverse(
#             "project_ownership_transfers",
#             kwargs={"project_id": self.project.id},
#         )

#         for user in (self.owner, self.admin, self.developer):
#             with self.subTest(user=user.username):
#                 self.client.force_login(user)

#                 response = self.client.get(url)

#                 self.assertEqual(response.status_code, 200)

#     def test_unauthenticated_user_cannot_view_ownership_transfer_page(self):
#         url = reverse(
#             "project_ownership_transfers",
#             kwargs={"project_id": self.project.id},
#         )

#         response = self.client.get(url)

#         self.assertEqual(response.status_code, 302)

#     def test_developer_cannot_directly_transfer_ownership(self):
#         url = reverse(
#             "project_direct_ownership_transfer",
#             kwargs={"project_id": self.project.id},
#         )

#         self.client.force_login(self.developer)

#         response = self.client.post(url)

#         self.project.refresh_from_db()

#         self.assertEqual(response.status_code, 302)
#         self.assertEqual(self.project.owner, self.owner)

#     def test_developer_cannot_propose_ownership_transfer(self):
#         url = reverse(
#             "project_propose_ownership_transfer",
#             kwargs={"project_id": self.project.id},
#         )

#         self.client.force_login(self.developer)

#         response = self.client.post(url)

#         self.assertEqual(response.status_code, 302)

#         self.assertEqual(
#             OwnershipTransfer.objects.filter(
#                 project=self.project
#             ).count(),
#             0,
#         )

#     def test_developer_cannot_vote_on_ownership_transfer(self):
#         transfer = create_ownership_transfer_proposal(
#             project=self.project,
#             proposer=self.admin,
#             new_owner=self.developer,
#         )

#         url = reverse(
#             "project_ownership_transfer_vote",
#             kwargs={
#                 "project_id": self.project.id,
#                 "transfer_id": transfer.id,
#             },
#         )

#         self.client.force_login(self.developer)

#         response = self.client.post(
#             url,
#             {"choice": OwnershipTransferVote.Choice.APPROVE},
#         )

#         self.assertEqual(response.status_code, 302)

#         self.assertFalse(
#             OwnershipTransferVote.objects.filter(
#                 transfer=transfer,
#                 voter=self.developer,
#             ).exists()
#         )

#     def test_only_proposer_can_cancel_ownership_transfer(self):
#         transfer = create_ownership_transfer_proposal(
#             project=self.project,
#             proposer=self.admin,
#             new_owner=self.developer,
#         )

#         url = reverse(
#             "project_ownership_transfer_cancel",
#             kwargs={
#                 "project_id": self.project.id,
#                 "transfer_id": transfer.id,
#             },
#         )

#         self.client.force_login(self.owner)

#         response = self.client.post(url)

#         transfer.refresh_from_db()

#         self.assertEqual(response.status_code, 302)
#         self.assertEqual(
#             transfer.status,
#             OwnershipTransfer.Status.PENDING,
#         )

#     def test_ownership_transfer_actions_require_post(self):
#         direct_url = reverse(
#             "project_direct_ownership_transfer",
#             kwargs={"project_id": self.project.id},
#         )

#         propose_url = reverse(
#             "project_propose_ownership_transfer",
#             kwargs={"project_id": self.project.id},
#         )

#         self.client.force_login(self.owner)

#         self.assertEqual(
#             self.client.get(direct_url).status_code,
#             405,
#         )

#         self.client.force_login(self.admin)

#         self.assertEqual(
#             self.client.get(propose_url).status_code,
#             405,
#         )

# class OwnershipTransferSuccessfulViewTests(TestCase):

#     def setUp(self):
#         self.owner = User.objects.create_user(
#             username="success_owner",
#             email="successowner@example.com",
#             password="testpassword123",
#         )

#         self.admin = User.objects.create_user(
#             username="success_admin",
#             email="successadmin@example.com",
#             password="testpassword123",
#         )

#         self.developer = User.objects.create_user(
#             username="success_developer",
#             email="successdeveloper@example.com",
#             password="testpassword123",
#         )

#         self.project = create_project(
#             user=self.owner,
#             name="Successful View Test Project",
#             description="Testing successful ownership actions.",
#             deletion_policy="owner_only",
#         )

#         self.admin_role = ProjectRole.objects.get(
#             project=self.project,
#             name="Administrator",
#         )

#         self.developer_role = ProjectRole.objects.get(
#             project=self.project,
#             name="Developer",
#         )

#         ProjectMembership.objects.create(
#             project=self.project,
#             user=self.admin,
#             role=self.admin_role,
#         )

#         ProjectMembership.objects.create(
#             project=self.project,
#             user=self.developer,
#             role=self.developer_role,
#         )

#     def test_owner_can_directly_transfer_ownership(self):
#         url = reverse(
#             "project_direct_ownership_transfer",
#             kwargs={"project_id": self.project.id},
#         )

#         self.client.force_login(self.owner)

#         response = self.client.post(
#             url,
#             {"new_owner": self.developer.id},
#         )

#         self.project.refresh_from_db()

#         self.assertEqual(response.status_code, 302)
#         self.assertEqual(self.project.owner, self.developer)

#     def test_administrator_can_submit_ownership_proposal(self):
#         url = reverse(
#             "project_propose_ownership_transfer",
#             kwargs={"project_id": self.project.id},
#         )

#         self.client.force_login(self.admin)

#         response = self.client.post(
#             url,
#             {"new_owner": self.developer.id},
#         )

#         transfer = OwnershipTransfer.objects.get(
#             project=self.project,
#         )

#         self.assertEqual(response.status_code, 302)
#         self.assertEqual(transfer.proposed_by, self.admin)
#         self.assertEqual(transfer.proposed_owner, self.developer)
#         self.assertEqual(
#             transfer.status,
#             OwnershipTransfer.Status.PENDING,
#         )

#     def test_administrator_votes_through_view(self):
#         transfer = create_ownership_transfer_proposal(
#             project=self.project,
#             proposer=self.admin,
#             new_owner=self.developer,
#         )

#         url = reverse(
#             "project_ownership_transfer_vote",
#             kwargs={
#                 "project_id": self.project.id,
#                 "transfer_id": transfer.id,
#             },
#         )

#         # The owner is also an eligible Administrator.
#         self.client.force_login(self.owner)

#         first_response = self.client.post(
#             url,
#             {"choice": OwnershipTransferVote.Choice.APPROVE},
#         )

#         transfer.refresh_from_db()

#         self.assertEqual(first_response.status_code, 302)
#         self.assertEqual(
#             transfer.status,
#             OwnershipTransfer.Status.PENDING,
#         )

#         # The proposing Administrator casts the second approval.
#         self.client.force_login(self.admin)

#         second_response = self.client.post(
#             url,
#             {"choice": OwnershipTransferVote.Choice.APPROVE},
#         )

#         transfer.refresh_from_db()
#         self.project.refresh_from_db()

#         self.assertEqual(second_response.status_code, 302)
#         self.assertEqual(
#             transfer.status,
#             OwnershipTransfer.Status.APPROVED,
#         )
#         self.assertEqual(self.project.owner, self.developer)

#     def test_proposer_can_cancel_ownership_proposal(self):
#         transfer = create_ownership_transfer_proposal(
#             project=self.project,
#             proposer=self.admin,
#             new_owner=self.developer,
#         )

#         url = reverse(
#             "project_ownership_transfer_cancel",
#             kwargs={
#                 "project_id": self.project.id,
#                 "transfer_id": transfer.id,
#             },
#         )

#         self.client.force_login(self.admin)

#         response = self.client.post(url)

#         transfer.refresh_from_db()

#         self.assertEqual(response.status_code, 302)
#         self.assertEqual(
#             transfer.status,
#             OwnershipTransfer.Status.CANCELLED,
#         )
#         self.assertIsNotNone(transfer.resolved_at)