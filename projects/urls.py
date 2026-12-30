from django.urls import path
from . import views

urlpatterns = [
    path("create/", views.project_create_view, name="project_create"),
    path("", views.project_dashboard_view, name="project_dashboard"),
    path("<int:project_id>/", views.project_detail_view, name="project_detail"),
    path("<int:project_id>/edit/", views.project_edit_view, name="project_edit"),
    path("<int:project_id>/invite/", views.project_invite_view, name="project_invite"),
    path("<int:project_id>/invitations/", views.project_invitations_view, name="project_invitations"),
    path("invitation/<uuid:token>/accept/", views.project_invitation_accept_view, name="project_invitation_accept"),
    path("invitation/<uuid:token>/decline/", views.project_invitation_decline_view, name="project_invitation_decline"),
    path("<int:project_id>/invitations/<int:invitation_id>/revoke/", views.project_invitation_revoke_view, name="project_invitation_revoke",),
    path("<int:project_id>/invitations/<int:invitation_id>/resend/", views.project_invitation_resend_view, name="project_invitation_resend",),
    path("<int:project_id>/members/", views.project_memberships_view, name="project_memberships",),
    path("<int:project_id>/members/<int:membership_id>/change-role/", views.project_member_role_change_view, name="project_member_role_change",),
    path("<int:project_id>/members/<int:membership_id>/remove/", views.project_member_remove_view, name="project_member_remove",),
    path("<int:project_id>/members/<int:membership_id>/<str:action>/", views.project_member_status_change_view, name="project_member_status_change",),
    path("<int:project_id>/leave/", views.project_leave_view, name="project_leave",),
    path("<int:project_id>/ownership-transfers/", views.project_ownership_transfers_view, name="project_ownership_transfers",),
    path("<int:project_id>/ownership-transfers/direct/", views.project_direct_ownership_transfer_view, name="project_direct_ownership_transfer",),
    path("<int:project_id>/ownership-transfers/propose/", views.project_propose_ownership_transfer_view, name="project_propose_ownership_transfer",),
    path("<int:project_id>/ownership-transfers/<int:transfer_id>/vote/", views.project_ownership_transfer_vote_view, name="project_ownership_transfer_vote",),
    path("<int:project_id>/ownership-transfers/<int:transfer_id>/cancel/", views.project_ownership_transfer_cancel_view, name="project_ownership_transfer_cancel",),
    path("projects/<int:project_id>/activity/", views.project_activity_view, name="project_activity",),
]
