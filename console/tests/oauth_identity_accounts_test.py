# -*- coding: utf-8 -*-
"""Explicit external identity binding and ordinary-user provisioning."""
import os
from unittest import TestCase, mock

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.test_settings")
import django  # noqa: E402

django.setup()

from django.contrib.auth.hashers import is_password_usable  # noqa: E402
from console.models.main import ConsoleSysConfig, OAuthIdentityFlow, OAuthServices, UserOAuthServices  # noqa: E402
from console.services.oauth_identity_config import ProviderProfile  # noqa: E402
from console.services.oauth_identity_accounts import IdentityError, identity_service, resolve_identity_account  # noqa: E402
from www.models.main import TenantEnterprise, Users  # noqa: E402


class IdentityFixture:
    def setUp(self):
        self.eid = "identity-account-tests"
        self.enterprise = TenantEnterprise.objects.create(enterprise_id=self.eid, enterprise_name="Identity")
        self.user = Users.objects.create(nick_name="identity-existing",
                                         email="existing@example.invalid",
                                         enterprise_id=self.eid,
                                         is_active=True,
                                         sys_admin=False)
        self.other = Users.objects.create(nick_name="identity-other",
                                          email="other@example.invalid",
                                          enterprise_id=self.eid,
                                          is_active=True,
                                          sys_admin=False)
        self.service = OAuthServices.objects.create(name="Identity account",
                                                    oauth_type="auth0",
                                                    client_id="$CLIENT_ID",
                                                    client_secret="$CLIENT_SECRET",
                                                    home_url="https://example.auth0.com",
                                                    redirect_uri="https://console.example.com/console/oauth/identity/callback",
                                                    eid=self.eid,
                                                    system=True,
                                                    is_console=True,
                                                    is_git=False,
                                                    enable=True)
        self.policy, self.policy_created = ConsoleSysConfig.objects.get_or_create(key="OAUTH_SERVICES",
                                                                                  defaults={
                                                                                      "enable": True,
                                                                                      "type": "json",
                                                                                      "value": "[]"
                                                                                  })
        self.old_policy_enable = self.policy.enable
        self.policy.enable = True
        self.policy.save()
        self.profile = ProviderProfile("auth0|external-subject", "External member", "new@example.invalid", True)
        self.addCleanup(self.cleanup)

    def cleanup(self):
        ids = list(OAuthServices.objects.filter(eid=self.eid).values_list("pk", flat=True))
        UserOAuthServices.objects.filter(service_id__in=ids).delete()
        OAuthIdentityFlow.objects.filter(service_id__in=ids).delete()
        OAuthServices.objects.filter(eid=self.eid).delete()
        Users.objects.filter(enterprise_id=self.eid).delete()
        TenantEnterprise.objects.filter(enterprise_id=self.eid).delete()
        if self.policy_created:
            self.policy.delete()
        else:
            ConsoleSysConfig.objects.filter(pk=self.policy.pk).update(enable=self.old_policy_enable)

    def binding(self, user=None, **kwargs):
        values = dict(service_id=self.service.pk,
                      oauth_user_id=self.profile.subject,
                      user_id=(user or self.user).pk,
                      is_authenticated=True,
                      is_expired=False)
        values.update(kwargs)
        return UserOAuthServices.objects.create(**values)

    def error(self, code, fn, *args, **kwargs):
        with self.assertRaises(IdentityError) as caught:
            fn(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)


# capability_id: console.oauth.identity-accounts
class IdentityAccountTests(IdentityFixture, TestCase):
    def test_bound_login_resolves_subject_not_email(self):
        self.binding()
        self.assertEqual(resolve_identity_account(self.service, self.profile).pk, self.user.pk)

    def test_same_email_never_automatically_links(self):
        profile = ProviderProfile(self.profile.subject, "External", self.user.email, True)
        self.service.auto_create_user = True
        self.service.save()
        self.error("binding_required", resolve_identity_account, self.service, profile)
        self.assertFalse(UserOAuthServices.objects.filter(service_id=self.service.pk).exists())

    def test_binding_requires_same_enterprise_active_local_account(self):
        for field, value in (("enterprise_id", "other-enterprise"), ("is_active", False)):
            with self.subTest(field=field):
                Users.objects.filter(pk=self.user.pk).update(**{field: value})
                self.error("identity_unavailable", resolve_identity_account, self.service, self.profile, "bind", self.user.pk)
                Users.objects.filter(pk=self.user.pk).update(enterprise_id=self.eid, is_active=True)

    def test_explicit_binding_works_without_email_and_never_stores_provider_tokens(self):
        profile = ProviderProfile(self.profile.subject, "Member")
        result = resolve_identity_account(self.service, profile, "bind", self.user.pk)
        row = UserOAuthServices.objects.get(service_id=self.service.pk)
        self.assertEqual(result.pk, self.user.pk)
        self.assertEqual(row.oauth_user_id, profile.subject)
        self.assertFalse(row.access_token or row.refresh_token or row.code)

    def test_repeat_binding_is_idempotent(self):
        for _ in range(2):
            resolve_identity_account(self.service, self.profile, "bind", self.user.pk)
        self.assertEqual(UserOAuthServices.objects.filter(service_id=self.service.pk).count(), 1)

    def test_other_user_cannot_take_binding_and_user_cannot_bind_second_identity(self):
        self.binding()
        self.error("identity_conflict", resolve_identity_account, self.service, self.profile, "bind", self.other.pk)
        self.error("identity_conflict", resolve_identity_account, self.service, ProviderProfile("another-subject", "Another"),
                   "bind", self.user.pk)

    def test_duplicate_external_or_local_relations_fail_closed(self):
        self.binding()
        self.binding(user=self.other)
        self.error("identity_conflict", resolve_identity_account, self.service, self.profile)
        UserOAuthServices.objects.filter(service_id=self.service.pk).delete()
        self.binding()
        self.binding(oauth_user_id="another-subject")
        self.error("identity_conflict", resolve_identity_account, self.service, self.profile, "bind", self.user.pk)

    def test_bound_inactive_missing_or_cross_enterprise_user_is_rejected(self):
        row = self.binding()
        for value in (None, 99999999):
            row.user_id = value
            row.save()
            self.error("identity_unavailable", resolve_identity_account, self.service, self.profile)
        row.user_id = self.user.pk
        row.save()
        Users.objects.filter(pk=self.user.pk).update(is_active=False)
        self.error("identity_unavailable", resolve_identity_account, self.service, self.profile)
        Users.objects.filter(pk=self.user.pk).update(is_active=True, enterprise_id="foreign")
        self.addCleanup(lambda: Users.objects.filter(pk=self.user.pk).delete())
        self.error("identity_unavailable", resolve_identity_account, self.service, self.profile)

    def test_new_user_creation_is_opt_in_and_requires_trusted_nonconflicting_email(self):
        self.error("binding_required", resolve_identity_account, self.service, self.profile)
        self.service.auto_create_user = True
        self.service.save()
        for profile in (ProviderProfile("no-email", "Member"), ProviderProfile("unverified", "Member", "new@example.invalid")):
            self.error("binding_required", resolve_identity_account, self.service, profile)
        user = resolve_identity_account(self.service, self.profile)
        self.assertEqual(user.enterprise_id, self.eid)
        self.assertTrue(user.is_active)
        self.assertFalse(user.sys_admin)
        self.assertFalse(is_password_usable(user.password))
        self.assertLessEqual(len(user.nick_name), 24)
        self.assertEqual(resolve_identity_account(self.service, self.profile).pk, user.pk)
        self.assertEqual(UserOAuthServices.objects.filter(service_id=self.service.pk).count(), 1)

    def test_identity_is_scoped_by_service(self):
        self.binding()
        self.service.pk = None
        self.service.name = "Second identity"
        self.service.save()
        self.error("binding_required", resolve_identity_account, self.service, self.profile)

    def test_service_policy_and_flags_are_rechecked(self):
        self.binding()
        for field, bad, good in (("enable", False, True), ("is_deleted", True, False), ("system", False, True),
                                 ("is_console", False, True), ("is_git", True, False)):
            with self.subTest(field=field):
                OAuthServices.objects.filter(pk=self.service.pk).update(**{field: bad})
                self.error("identity_unavailable", identity_service, self.service.pk)
                OAuthServices.objects.filter(pk=self.service.pk).update(**{field: good})
        self.policy.enable = False
        self.policy.save()
        self.error("identity_unavailable", identity_service, self.service.pk)

    def test_uninitialized_enterprise_is_never_bootstrapped(self):
        self.service.auto_create_user = True
        self.service.save()
        Users.objects.filter(enterprise_id=self.eid).delete()
        self.error("identity_unavailable", resolve_identity_account, self.service, self.profile)

    def test_feishu_tenant_checked_even_for_existing_binding(self):
        self.service.oauth_type = "feishu"
        self.service.provider_config = {"tenant_key": "$TENANT"}
        self.service.save()
        self.binding()
        self.error("identity_unavailable", resolve_identity_account, self.service, self.profile)
        profile = ProviderProfile(self.profile.subject, "Member", tenant_key="$TENANT")
        self.assertEqual(resolve_identity_account(self.service, profile).pk, self.user.pk)

    def test_malformed_or_out_of_range_service_ids_fail_cleanly(self):
        for value in (None, "bad", "9" * 200, 0, -1, True):
            with self.subTest(value=value):
                self.error("identity_unavailable", identity_service, value)

    def test_malformed_feishu_configuration_fails_cleanly(self):
        self.service.oauth_type = "feishu"
        self.service.provider_config = []
        self.service.save()
        self.error("identity_unavailable", identity_service, self.service.pk)

    def test_provisioning_uses_shared_policy_lock_and_rejects_cross_enterprise_email_reuse(self):
        from django.db.models.query import QuerySet
        self.service.auto_create_user = True
        self.service.save()
        locked_models = []
        original = QuerySet.select_for_update

        def lock(query, *args, **kwargs):
            locked_models.append(query.model)
            return original(query, *args, **kwargs)

        with mock.patch.object(QuerySet, "select_for_update", autospec=True, side_effect=lock):
            created = resolve_identity_account(self.service, self.profile)
        self.assertIn(ConsoleSysConfig, locked_models)
        self.assertLess(locked_models.index(OAuthServices), locked_models.index(ConsoleSysConfig))
        other_eid = self.eid + "-foreign"
        foreign = TenantEnterprise.objects.create(enterprise_id=other_eid, enterprise_name="Foreign")
        member = Users.objects.create(nick_name="identity-foreign",
                                      email="foreign@example.invalid",
                                      enterprise_id=other_eid,
                                      is_active=True)
        service = OAuthServices.objects.create(name="Foreign identity",
                                               oauth_type="auth0",
                                               client_id="$CLIENT_ID",
                                               client_secret="$CLIENT_SECRET",
                                               home_url=self.service.home_url,
                                               redirect_uri=self.service.redirect_uri,
                                               eid=other_eid,
                                               system=True,
                                               is_console=True,
                                               is_git=False,
                                               enable=True,
                                               auto_create_user=True)

        def cleanup_foreign():
            UserOAuthServices.objects.filter(service_id=service.pk).delete()
            service.delete()
            Users.objects.filter(enterprise_id=other_eid).delete()
            foreign.delete()

        self.addCleanup(cleanup_foreign)
        self.error("binding_required", resolve_identity_account, service, self.profile)
        self.assertEqual(Users.objects.filter(email__iexact=self.profile.email).count(), 1)
        self.assertNotEqual(created.pk, member.pk)

    def collation_candidates(self):
        """Emulate MySQL's case/accent-insensitive, PAD SPACE candidate lookup."""
        original_filter = UserOAuthServices.objects.filter

        def candidate_filter(*args, **kwargs):
            if "oauth_user_id" in kwargs and kwargs.get("service_id") == self.service.pk:
                return original_filter(service_id=self.service.pk).order_by("pk")
            return original_filter(*args, **kwargs)

        return mock.patch.object(UserOAuthServices.objects, "filter", side_effect=candidate_filter)

    def test_collation_aliases_do_not_authenticate_an_existing_opaque_subject(self):
        self.binding(oauth_user_id="auth0|CaseSensitive")
        variants = ("auth0|casesensitive", "auth0|CaseSensitivé", "auth0|CaseSensitive ")
        with self.collation_candidates():
            for subject in variants:
                with self.subTest(subject=subject):
                    self.error("binding_required", resolve_identity_account, self.service, ProviderProfile(subject, "Member"))

    def test_exact_subject_after_multiple_collation_aliases_resolves_its_own_user(self):
        for alias in ("auth0|casesensitive", "auth0|CaseSensitivé", "auth0|CaseSensitive "):
            self.binding(user=self.other, oauth_user_id=alias)
        self.binding(oauth_user_id="auth0|CaseSensitive")
        with self.collation_candidates():
            user = resolve_identity_account(self.service, ProviderProfile("auth0|CaseSensitive", "Member"))
        self.assertEqual(user.pk, self.user.pk)

    def test_duplicate_exact_subjects_after_collation_aliases_still_fail_closed(self):
        for alias in ("auth0|casesensitive", "auth0|CaseSensitivé", "auth0|CaseSensitive "):
            self.binding(user=self.other, oauth_user_id=alias)
        self.binding(oauth_user_id="auth0|CaseSensitive")
        self.binding(user=self.other, oauth_user_id="auth0|CaseSensitive")
        with self.collation_candidates():
            self.error("identity_conflict", resolve_identity_account, self.service,
                       ProviderProfile("auth0|CaseSensitive", "Member"))
