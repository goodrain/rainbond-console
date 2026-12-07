# -*- coding: utf-8 -*-
"""User offboarding must never orphan teams or leave partial ownership changes."""
import os
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.test_settings")

import django  # noqa: E402

django.setup()

from django.test import TestCase  # noqa: E402
from django.utils import timezone  # noqa: E402
from console.exception.main import ServiceHandleException  # noqa: E402
from console.models.main import EnterpriseUserPerm, UserAccessKey, UserOAuthServices, UserRole  # noqa: E402
from console.services.user_deletion import user_deletion_service  # noqa: E402
from console.services.user_services import user_services  # noqa: E402
from www.models.main import PermRelTenant, ServiceGroup, TenantEnterprise, Tenants, Users  # noqa: E402


# capability_id: console.users.delete-with-team-transfer
class UserDeletionTransferTests(TestCase):
    def setUp(self):
        self.enterprise = TenantEnterprise.objects.create(enterprise_id="offboarding", enterprise_name="Offboarding")
        self.other_enterprise = TenantEnterprise.objects.create(enterprise_id="other", enterprise_name="Other")
        self.actor = self.user("administrator")
        self.target = self.user("leaving")
        self.receiver = self.user("receiver")
        self.alternate = self.user("alternate")
        EnterpriseUserPerm.objects.create(enterprise_id=self.enterprise.enterprise_id,
                                          user_id=self.actor.pk,
                                          identity="admin",
                                          token="$TEST_ACTOR_PERMISSION")
        self.owned = self.team("owned", self.target)
        self.second = self.team("second", self.target)
        self.joined = self.team("joined", self.alternate)
        for team in (self.owned, self.second, self.joined):
            self.member(team, self.target)
        self.member(self.second, self.receiver)
        self.role = UserRole.objects.create(user_id=str(self.receiver.pk), role_id="existing-role")
        self.audit = mock.patch("console.services.user_deletion.operation_log_service")
        self.audit.start()
        self.addCleanup(self.audit.stop)
        self.oauth = mock.patch.object(user_services, "check_user_is_enterprise_center_user", return_value=(None, None))
        self.oauth.start()
        self.addCleanup(self.oauth.stop)

    def user(self, name, **fields):
        values = dict(nick_name=name,
                      email=name + "@example.invalid",
                      enterprise_id=self.enterprise.enterprise_id,
                      is_active=True)
        values.update(fields)
        return Users.objects.create(**values)

    def team(self, name, owner, enterprise_id=None):
        return Tenants.objects.create(tenant_id=name,
                                      tenant_name=name,
                                      tenant_alias=name.title(),
                                      namespace=name,
                                      creater=owner.pk,
                                      enterprise_id=enterprise_id or self.enterprise.enterprise_id)

    def member(self, team, user):
        return PermRelTenant.objects.create(tenant_id=team.pk, user_id=user.pk, enterprise_id=self.enterprise.pk, identity="")

    def preview(self):
        return user_deletion_service.preview(self.enterprise.enterprise_id, self.target.pk, self.actor)

    def payload(self, **values):
        data = dict(default_owner_id=self.receiver.pk,
                    owner_overrides={},
                    ownership_version=self.preview()["ownership_version"])
        data.update(values)
        return data

    def delete(self, data=None, actor=None):
        return user_deletion_service.delete(self.enterprise.enterprise_id, self.target.pk, actor or self.actor, data)

    def assert_unchanged(self):
        self.assertTrue(Users.objects.filter(pk=self.target.pk).exists())
        self.assertEqual(set(Tenants.objects.filter(creater=self.target.pk).values_list("tenant_id", flat=True)),
                         {self.owned.tenant_id, self.second.tenant_id})
        self.assertFalse(PermRelTenant.objects.filter(tenant_id=self.owned.pk, user_id=self.receiver.pk).exists())

    def test_preview_distinguishes_owned_and_joined_and_includes_owner_without_membership(self):
        PermRelTenant.objects.filter(tenant_id=self.owned.pk, user_id=self.target.pk).delete()
        ServiceGroup.objects.create(tenant_id=self.owned.tenant_id,
                                    group_name="Running app",
                                    region_name="region-a",
                                    create_time=timezone.now(),
                                    update_time=timezone.now())
        result = self.preview()
        self.assertEqual({team["tenant_id"] for team in result["owned_teams"]}, {"owned", "second"})
        self.assertEqual([team["tenant_id"] for team in result["joined_teams"]], ["joined"])
        self.assertEqual(result["owned_teams"][0]["app_count"], 1)
        self.assertEqual(result["joined_teams"][0]["owner_name"], self.alternate.get_name())

    def test_adds_nonmember_before_transferring_and_preserves_existing_membership_and_roles(self):
        data = self.payload()
        existing_membership = PermRelTenant.objects.get(tenant_id=self.second.pk, user_id=self.receiver.pk)
        real_delete = user_services.delete_user

        def check_membership_before_delete(user_id):
            self.assertTrue(PermRelTenant.objects.filter(tenant_id=self.owned.pk, user_id=self.receiver.pk).exists())
            self.assertFalse(Tenants.objects.filter(creater=self.target.pk).exists())
            return real_delete(user_id)

        with mock.patch.object(user_services, "delete_user", side_effect=check_membership_before_delete):
            result = self.delete(data)
        self.assertEqual(result["transferred_count"], 2)
        self.assertEqual(result["added_membership_count"], 1)
        self.assertFalse(Users.objects.filter(pk=self.target.pk).exists())
        self.assertFalse(PermRelTenant.objects.filter(user_id=self.target.pk).exists())
        self.assertEqual(Tenants.objects.get(pk=self.joined.pk).creater, self.alternate.pk)
        self.assertEqual(
            PermRelTenant.objects.filter(tenant_id=self.second.pk, user_id=self.receiver.pk).get().pk, existing_membership.pk)
        self.assertTrue(UserRole.objects.filter(pk=self.role.pk).exists())
        self.assertEqual(Tenants.objects.count(), 3)

    def test_explicit_assignments_override_default_across_all_teams(self):
        self.delete(self.payload(owner_overrides={self.second.tenant_id: self.alternate.pk}))
        self.assertEqual(Tenants.objects.get(pk=self.owned.pk).creater, self.receiver.pk)
        self.assertEqual(Tenants.objects.get(pk=self.second.pk).creater, self.alternate.pk)
        self.assertTrue(PermRelTenant.objects.filter(tenant_id=self.second.pk, user_id=self.alternate.pk).exists())

    def test_membership_exists_before_ownership_is_saved(self):
        data = self.payload()
        original_save = Tenants.save
        checked = []

        def check_before_save(team, *args, **kwargs):
            self.assertTrue(PermRelTenant.objects.filter(tenant_id=team.pk, user_id=team.creater).exists())
            checked.append(team.pk)
            return original_save(team, *args, **kwargs)

        with mock.patch.object(Tenants, "save", autospec=True, side_effect=check_before_save):
            self.delete(data)
        self.assertEqual(set(checked), {self.owned.pk, self.second.pk})

    def test_all_teams_can_be_assigned_without_a_default(self):
        self.delete(
            self.payload(default_owner_id=None,
                         owner_overrides={
                             self.owned.tenant_id: self.receiver.pk,
                             self.second.tenant_id: self.alternate.pk
                         }))
        self.assertFalse(Users.objects.filter(pk=self.target.pk).exists())

    def test_historical_duplicate_memberships_do_not_block_handover_or_add_more_rows(self):
        self.member(self.second, self.receiver)
        self.delete(self.payload())
        self.assertEqual(PermRelTenant.objects.filter(tenant_id=self.second.pk, user_id=self.receiver.pk).count(), 2)
        self.assertEqual(Tenants.objects.get(pk=self.second.pk).creater, self.receiver.pk)

    def test_transaction_rolls_back_membership_and_ownership_when_deletion_fails(self):
        data = self.payload()
        with mock.patch.object(user_services, "delete_user", side_effect=RuntimeError("storage unavailable")):
            with self.assertRaises(RuntimeError):
                self.delete(data)
        self.assert_unchanged()

    def test_empty_legacy_delete_rejects_owned_teams(self):
        with self.assertRaises(ServiceHandleException) as error:
            self.delete()
        self.assertEqual(error.exception.status_code, 409)
        self.assert_unchanged()

    def test_legacy_service_cannot_bypass_owned_team_guard(self):
        with self.assertRaises(ServiceHandleException):
            user_services.delete_user(self.target.pk)
        self.assert_unchanged()

    def test_legacy_delete_without_owned_teams_still_cleans_memberships_and_credentials(self):
        Tenants.objects.filter(creater=self.target.pk).update(creater=self.alternate.pk)
        UserRole.objects.create(user_id=str(self.target.pk), role_id="deleted-role")
        UserAccessKey.objects.create(user_id=self.target.pk, note="test", access_key="$TEST_ACCESS_KEY")
        UserOAuthServices.objects.create(user_id=self.target.pk)
        self.delete()
        self.assertFalse(Users.objects.filter(pk=self.target.pk).exists())
        self.assertFalse(PermRelTenant.objects.filter(user_id=self.target.pk).exists())
        self.assertFalse(UserRole.objects.filter(user_id=str(self.target.pk)).exists())
        self.assertFalse(UserAccessKey.objects.filter(user_id=self.target.pk).exists())
        self.assertFalse(UserOAuthServices.objects.filter(user_id=self.target.pk).exists())

    def test_new_owned_team_after_preview_requires_refresh(self):
        data = self.payload()
        extra = self.team("new-owned", self.target)
        with self.assertRaises(ServiceHandleException) as error:
            self.delete(data)
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(Tenants.objects.get(pk=extra.pk).creater, self.target.pk)
        self.assertFalse(PermRelTenant.objects.filter(tenant_id=extra.pk, user_id=self.receiver.pk).exists())

    def test_changed_ownership_after_preview_requires_refresh(self):
        data = self.payload()
        Tenants.objects.filter(pk=self.second.pk).update(creater=self.alternate.pk)
        with self.assertRaises(ServiceHandleException) as error:
            self.delete(data)
        self.assertEqual(error.exception.status_code, 409)
        self.assertTrue(Users.objects.filter(pk=self.target.pk).exists())

    def test_partial_assignment_rejected_before_any_mutation(self):
        with self.assertRaises(ServiceHandleException):
            self.delete(self.payload(default_owner_id=None, owner_overrides={self.owned.tenant_id: self.receiver.pk}))
        self.assert_unchanged()

    def test_receivers_must_be_active_users_in_same_enterprise_and_not_target(self):
        inactive = self.user("inactive", is_active=False)
        outsider = self.user("outsider", enterprise_id=self.other_enterprise.enterprise_id)
        for receiver_id in (inactive.pk, outsider.pk, self.target.pk, 999999, True, {}, "invalid"):
            with self.subTest(receiver=receiver_id), self.assertRaises(ServiceHandleException):
                self.delete(self.payload(default_owner_id=receiver_id))
            self.assert_unchanged()

    def test_invalid_overrides_cannot_claim_joined_or_other_enterprise_teams(self):
        for overrides in ([self.receiver.pk], {"joined": self.receiver.pk}, {"foreign": self.receiver.pk}):
            with self.subTest(overrides=overrides), self.assertRaises(ServiceHandleException):
                self.delete(self.payload(owner_overrides=overrides))
            self.assert_unchanged()

    def test_self_delete_nonadmin_and_cross_enterprise_are_forbidden(self):
        for actor in (self.target, self.receiver, self.user("foreign-admin", sys_admin=True, enterprise_id="other")):
            with self.subTest(actor=actor.pk), self.assertRaises(ServiceHandleException) as error:
                self.delete(self.payload(), actor=actor)
            self.assertEqual(error.exception.status_code, 403)
            self.assert_unchanged()

    def test_protected_initial_and_system_accounts_cannot_be_deleted(self):
        for fields in ({"sys_admin": True}, {"sys_admin": False}):
            Users.objects.filter(pk=self.target.pk).update(**fields)
            if not fields["sys_admin"]:
                EnterpriseUserPerm.objects.create(user_id=self.target.pk,
                                                  enterprise_id="offboarding",
                                                  identity="admin",
                                                  token="$TEST_PROTECTED_ADMIN",
                                                  is_initial_enterprise_admin=True)
            with self.subTest(fields=fields), self.assertRaises(ServiceHandleException):
                self.preview()

    def test_cross_enterprise_target_and_owned_teams_are_not_exposed_or_orphaned(self):
        with self.assertRaises(ServiceHandleException) as error:
            user_deletion_service.preview("other", self.target.pk, self.actor)
        self.assertEqual(error.exception.status_code, 403)
        self.team("foreign-owned", self.target, enterprise_id="other")
        with self.assertRaises(ServiceHandleException):
            self.preview()

    def test_candidates_exclude_target_inactive_and_foreign_and_report_team_memberships(self):
        self.user("inactive-candidate", is_active=False)
        self.user("foreign-candidate", enterprise_id="other")
        result = user_deletion_service.candidates("offboarding", self.target.pk, self.actor, query="receiver")
        self.assertEqual([user["user_id"] for user in result["list"]], [self.receiver.pk])
        self.assertEqual(result["list"][0]["member_team_ids"], [self.second.tenant_id])
        all_result = user_deletion_service.candidates("offboarding", self.target.pk, self.actor)
        self.assertEqual({user["user_id"] for user in all_result["list"]}, {self.actor.pk, self.receiver.pk, self.alternate.pk})

    def test_candidates_validate_pagination(self):
        for page, size in ((0, 20), (1, 0), (1, 101), ("bad", 20)):
            with self.subTest(page=page, size=size), self.assertRaises(ServiceHandleException):
                user_deletion_service.candidates("offboarding", self.target.pk, self.actor, page=page, page_size=size)

    def test_oauth_failure_rolls_back_local_transfer_and_user_cleanup(self):
        data = self.payload()
        oauth = mock.Mock()
        oauth.delete_user.side_effect = RuntimeError("identity provider unavailable")
        with mock.patch.object(user_services,
                               "check_user_is_enterprise_center_user",
                               return_value=(oauth, SimpleNamespace(oauth_user_id="external-user"))):
            with self.assertRaises(ServiceHandleException):
                self.delete(data)
        self.assert_unchanged()
        oauth.delete_user.assert_called_once_with("offboarding", "external-user")

    def test_success_records_team_transfers_and_user_deletion(self):
        with mock.patch("console.services.user_deletion.operation_log_service") as audit:
            self.delete(self.payload())
        self.assertEqual(audit.create_team_log.call_count, 2)
        audit.create_enterprise_log.assert_called_once()

    def test_delete_view_and_preview_views_use_same_contract(self):
        from console.views.user import EnterPriseUsersUDView
        from console.views.user_deletion import UserDeletionPreviewView
        preview = UserDeletionPreviewView()
        preview.user = self.actor
        response = preview.get(SimpleNamespace(), "offboarding", str(self.target.pk))
        self.assertEqual(response.data["data"]["bean"]["owned_teams"][0]["tenant_id"], self.owned.tenant_id)
        view = EnterPriseUsersUDView()
        view.user = self.actor
        response = view.delete(SimpleNamespace(data=self.payload()), "offboarding", str(self.target.pk))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["bean"]["transferred_count"], 2)

    def transfer_view(self):
        from console.views.user import UserPemTraView
        view = UserPemTraView()
        view.user = self.target
        view.tenant = self.owned
        view.response_region = ""
        return view

    def test_single_team_transfer_also_adds_nonmember_before_ownership_change(self):
        from console.views import user as module
        with mock.patch.object(module, "operation_log_service"):
            response = self.transfer_view().post(SimpleNamespace(data={"user_id": self.receiver.pk}), self.owned.tenant_name)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Tenants.objects.get(pk=self.owned.pk).creater, self.receiver.pk)
        self.assertTrue(PermRelTenant.objects.filter(tenant_id=self.owned.pk, user_id=self.receiver.pk).exists())

    def test_single_team_transfer_rechecks_owner_instead_of_using_stale_view_context(self):
        view = self.transfer_view()
        Tenants.objects.filter(pk=self.owned.pk).update(creater=self.alternate.pk)
        with self.assertRaises(ServiceHandleException):
            view.post(SimpleNamespace(data={"user_id": self.receiver.pk}), self.owned.tenant_name)
        self.assertEqual(Tenants.objects.get(pk=self.owned.pk).creater, self.alternate.pk)
        self.assertFalse(PermRelTenant.objects.filter(tenant_id=self.owned.pk, user_id=self.receiver.pk).exists())

    def test_single_team_transfer_rejects_deleted_inactive_self_and_foreign_recipients(self):
        inactive = self.user("inactive-owner", is_active=False)
        foreign = self.user("foreign-owner", enterprise_id="other")
        for receiver in (self.target.pk, inactive.pk, foreign.pk, 999999):
            with self.subTest(receiver=receiver), self.assertRaises(ServiceHandleException):
                self.transfer_view().post(SimpleNamespace(data={"user_id": receiver}), self.owned.tenant_name)
            self.assert_unchanged()

    def test_candidates_view_returns_the_paged_contract(self):
        from console.views.user_deletion import UserDeletionCandidatesView
        view = UserDeletionCandidatesView()
        view.user = self.actor
        response = view.get(SimpleNamespace(GET={
            "query": "receiver",
            "page": "1",
            "page_size": "10"
        }), "offboarding", str(self.target.pk))
        self.assertEqual(response.data["data"]["total"], 1)
        self.assertEqual(response.data["data"]["list"][0]["member_team_ids"], [self.second.tenant_id])
