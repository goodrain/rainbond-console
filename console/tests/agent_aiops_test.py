# -*- coding: utf-8 -*-
import datetime
import json
import os
import sys
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "openapi-client")))
sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")


def _load_test_dependencies():
    import django
    from django.test import SimpleTestCase
    from rest_framework.test import APIRequestFactory, force_authenticate

    django.setup()

    from console.services.mcp_query_service import mcp_query_service
    from console.services.rainskills_tool_audit_policy import classify_tool
    from console.views.agent_aiops import (
        AgentAIOpsResourceMapView,
        AgentAIOpsTeamMembersView,
        AgentKubernetesAutoBootstrapView,
    )
    return (
        SimpleTestCase,
        APIRequestFactory,
        force_authenticate,
        mcp_query_service,
        classify_tool,
        AgentKubernetesAutoBootstrapView,
        AgentAIOpsResourceMapView,
        AgentAIOpsTeamMembersView,
    )


(
    _RuntimeSimpleTestCase,
    APIRequestFactory,
    force_authenticate,
    mcp_query_service,
    classify_tool,
    AgentKubernetesAutoBootstrapView,
    AgentAIOpsResourceMapView,
    AgentAIOpsTeamMembersView,
) = _load_test_dependencies()

if TYPE_CHECKING:
    from django.test import SimpleTestCase
else:
    SimpleTestCase = _RuntimeSimpleTestCase


class _FakeQuerySet(list):
    def filter(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def first(self):
        return self[0] if self else None

    def exists(self):
        return bool(self)


class AgentAIOpsViewsTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.auto_bootstrap_view = AgentKubernetesAutoBootstrapView.as_view()
        self.resource_map_view = AgentAIOpsResourceMapView.as_view()
        self.team_members_view = AgentAIOpsTeamMembersView.as_view()

    @staticmethod
    def _service_user(enterprise_id="eid-1", sys_admin=False):
        return SimpleNamespace(
            user_id=1,
            nick_name="agent-svc",
            enterprise_id=enterprise_id,
            is_authenticated=True,
            sys_admin=sys_admin,
        )

    def _service_token_patch(self, enterprise_id="eid-1", purpose="agent_service"):
        return mock.patch(
            "console.views.agent_llm_config.jwt_issuer.decode_jwt",
            return_value={"token_purpose": purpose, "enterprise_id": enterprise_id},
        )

    def test_internal_aiops_routes_are_registered(self):
        from django.urls import resolve

        self.assertIs(
            resolve("/console/internal/agent-kubernetes/auto-bootstrap").func.view_class,
            AgentKubernetesAutoBootstrapView,
        )
        self.assertIs(
            resolve("/console/internal/aiops/resource-map").func.view_class,
            AgentAIOpsResourceMapView,
        )
        self.assertIs(
            resolve("/console/internal/aiops/team-members").func.view_class,
            AgentAIOpsTeamMembersView,
        )

    def test_all_three_endpoints_reject_unauthenticated_and_non_service_tokens(self):
        unauth_requests = [
            (self.auto_bootstrap_view, self.factory.post(
                "/console/internal/agent-kubernetes/auto-bootstrap",
                data=json.dumps({"enterprise_id": "eid-1"}),
                content_type="application/json",
            )),
            (self.resource_map_view, self.factory.get("/console/internal/aiops/resource-map?enterprise_id=eid-1")),
            (self.team_members_view, self.factory.get("/console/internal/aiops/team-members?enterprise_id=eid-1")),
        ]
        for view, req in unauth_requests:
            resp = view(req)
            self.assertIn(resp.status_code, (401, 403))

        # Regular browser JWT (missing token_purpose=agent_service) must be rejected with 403.
        for view, req in [
            (self.auto_bootstrap_view, self.factory.post(
                "/console/internal/agent-kubernetes/auto-bootstrap",
                data=json.dumps({"enterprise_id": "eid-1"}),
                content_type="application/json",
            )),
            (self.resource_map_view, self.factory.get("/console/internal/aiops/resource-map?enterprise_id=eid-1")),
            (self.team_members_view, self.factory.get("/console/internal/aiops/team-members?enterprise_id=eid-1")),
        ]:
            force_authenticate(req, user=self._service_user(), token="browser-jwt")
            with self._service_token_patch(purpose="user_session"):
                resp = view(req)
            self.assertEqual(resp.status_code, 403)

        # Cross-enterprise mismatch must be rejected with 403.
        for view, req in [
            (self.auto_bootstrap_view, self.factory.post(
                "/console/internal/agent-kubernetes/auto-bootstrap",
                data=json.dumps({"enterprise_id": "eid-other"}),
                content_type="application/json",
            )),
            (self.resource_map_view, self.factory.get("/console/internal/aiops/resource-map?enterprise_id=eid-other")),
            (self.team_members_view, self.factory.get("/console/internal/aiops/team-members?enterprise_id=eid-other")),
        ]:
            force_authenticate(req, user=self._service_user("eid-1"), token="svc-token")
            with self._service_token_patch(enterprise_id="eid-1"):
                resp = view(req)
            self.assertEqual(resp.status_code, 403)

    def test_auto_bootstrap_multi_region_with_partial_failure_and_no_kubeconfig_log(self):
        request = self.factory.post(
            "/console/internal/agent-kubernetes/auto-bootstrap",
            data=json.dumps({}),
            content_type="application/json",
        )
        force_authenticate(request, user=self._service_user("eid-1"), token="svc-token")

        ent = SimpleNamespace(enterprise_id="eid-1", is_active=1)
        regions = [
            SimpleNamespace(region_name="rg-ok", region_alias="主集群"),
            SimpleNamespace(region_name="rg-fail", region_alias="备集群"),
            SimpleNamespace(region_name="rg-empty", region_alias="空集群"),
        ]
        secret_kubeconfig = "apiVersion: v1\nclusters:\n- name: secret-token-xyz\n"

        def fake_bootstrap(eid, rname, payload):
            if rname == "rg-ok":
                return ({"status": 200}, {
                    "bean": {
                        "region_name": "rg-ok",
                        "context_id": payload["context_id"],
                        "credential_profile": payload["credential_profile"],
                        "service_account": payload["service_account"],
                        "kubeconfig": secret_kubeconfig,
                    }
                })
            if rname == "rg-fail":
                raise RuntimeError("region unreachable")
            return ({"status": 200}, {"bean": {}})

        with self._service_token_patch("eid-1"), \
                mock.patch("console.views.agent_aiops.TenantEnterprise.objects.filter", return_value=_FakeQuerySet([ent])), \
                mock.patch("console.views.agent_aiops.region_repo.get_usable_regions", return_value=regions), \
                mock.patch(
                    "console.views.agent_aiops.platform_plugin_service.get_agent_credential_encryption_key_status",
                    side_effect=RuntimeError("agent not installed in region"),
                ), \
                mock.patch(
                    "console.views.agent_aiops.region_api.bootstrap_agent_kubeconfig",
                    side_effect=fake_bootstrap,
                ) as boot, \
                mock.patch("console.views.agent_aiops.logger") as mocked_logger:
            response = self.auto_bootstrap_view(request)

        self.assertEqual(response.status_code, 200)
        bean = response.data["data"]["bean"]
        self.assertEqual(bean["enterprise_id"], "eid-1")
        self.assertEqual(len(bean["items"]), 1)
        self.assertEqual(bean["items"][0], {
            "enterprise_id": "eid-1",
            "region_name": "rg-ok",
            "region_alias": "主集群",
            "context_id": "rg-ok",
            "credential_profile": "ops",
            "service_account": "rainbond-agent",
            "kubeconfig": secret_kubeconfig,
        })
        self.assertEqual(len(bean["errors"]), 2)
        self.assertEqual({e["region_name"] for e in bean["errors"]}, {"rg-fail", "rg-empty"})
        self.assertEqual(boot.call_count, 3)

        # Ensure raw kubeconfig is never passed to any logger call.
        for call in mocked_logger.method_calls:
            rendered = " ".join(str(arg) for arg in call.args) + str(call.kwargs)
            self.assertNotIn("secret-token-xyz", rendered)

    def test_auto_bootstrap_readonly_profile_uses_reader_service_account(self):
        request = self.factory.post(
            "/console/internal/agent-kubernetes/auto-bootstrap",
            data=json.dumps({
                "enterprise_id": "eid-1",
                "region_name": "rg-1",
                "credential_profile": "readonly",
            }),
            content_type="application/json",
        )
        force_authenticate(request, user=self._service_user("eid-1"), token="svc-token")

        region = SimpleNamespace(region_name="rg-1", region_alias="生产集群")
        with self._service_token_patch("eid-1"), \
                mock.patch("console.views.agent_aiops.TenantEnterprise.objects.filter",
                           return_value=_FakeQuerySet([SimpleNamespace(enterprise_id="eid-1")])), \
                mock.patch("console.views.agent_aiops.region_repo.get_enterprise_region_by_region_name", return_value=region), \
                mock.patch(
                    "console.views.agent_aiops.platform_plugin_service.get_agent_credential_encryption_key_status",
                    return_value={"configured": True},
                ), \
                mock.patch("console.views.agent_aiops.region_api.bootstrap_agent_kubeconfig",
                           return_value=({"status": 200}, {"bean": {"kubeconfig": "kc-ro"}})) as boot:
            response = self.auto_bootstrap_view(request)

        self.assertEqual(response.status_code, 200)
        bean = response.data["data"]["bean"]
        self.assertEqual(len(bean["items"]), 1)
        item = bean["items"][0]
        self.assertEqual(item["service_account"], "rainbond-agent-reader")
        self.assertEqual(item["context_id"], "rg-1:readonly")
        self.assertEqual(item["credential_profile"], "readonly")
        boot.assert_called_once_with(
            "eid-1",
            "rg-1",
            {
                "region_name": "rg-1",
                "context_id": "rg-1:readonly",
                "credential_profile": "readonly",
                "service_account": "rainbond-agent-reader",
            },
        )

    def test_auto_bootstrap_rejects_invalid_credential_profile(self):
        request = self.factory.post(
            "/console/internal/agent-kubernetes/auto-bootstrap",
            data=json.dumps({"enterprise_id": "eid-1", "credential_profile": "superadmin"}),
            content_type="application/json",
        )
        force_authenticate(request, user=self._service_user("eid-1"), token="svc-token")
        with self._service_token_patch("eid-1"):
            response = self.auto_bootstrap_view(request)
        self.assertEqual(response.status_code, 400)

    def test_resource_map_maps_components_and_classifies_app_type_hints(self):
        request = self.factory.get(
            "/console/internal/aiops/resource-map?enterprise_id=eid-1&region_name=rg-1&service_ids=s-web,s-db,s-ai"
        )
        force_authenticate(request, user=self._service_user("eid-1"), token="svc-token")

        tenant = SimpleNamespace(
            ID=10,
            tenant_id="tid-1",
            tenant_name="demo-team",
            tenant_alias="演示团队",
            namespace="custom-k8s-ns",
            enterprise_id="eid-1",
            is_active=True,
        )
        tr = SimpleNamespace(tenant_id="tid-1", region_name="rg-1", service_status=1)
        apps = [
            SimpleNamespace(ID=101, group_name="商城应用", k8s_app="shop", app_template_name=""),
            SimpleNamespace(ID=102, group_name="AI 推理服务", k8s_app="ai-engine-llm", app_template_name=""),
        ]
        services = [
            SimpleNamespace(
                service_id="s-web",
                tenant_id="tid-1",
                service_alias="grweb01",
                service_cname="API 网关",
                service_name="api-gateway",
                k8s_component_name="api-gateway",
                service_region="rg-1",
                extend_method="stateless_multiple",
                category="application",
                service_type="web",
                image="nginx:1.25",
                container_gpu=0,
                create_status="complete",
                min_node=2,
            ),
            SimpleNamespace(
                service_id="s-db",
                tenant_id="tid-1",
                service_alias="grdb01",
                service_cname="主数据库",
                service_name="postgres",
                k8s_component_name="postgres",
                service_region="rg-1",
                extend_method="state_singleton",
                category="store",
                service_type="postgresql",
                image="postgres:15",
                container_gpu=0,
                create_status="complete",
                min_node=1,
            ),
            SimpleNamespace(
                service_id="s-ai",
                tenant_id="tid-1",
                service_alias="grai01",
                service_cname="Qwen 推理",
                service_name="vllm-qwen",
                k8s_component_name="vllm-qwen",
                service_region="rg-1",
                extend_method="stateless_multiple",
                category="application",
                service_type="application",
                image="vllm/vllm-openai:latest",
                container_gpu=1,
                create_status="creating",
                min_node=1,
            ),
        ]
        relations = [
            SimpleNamespace(service_id="s-web", group_id=101),
            SimpleNamespace(service_id="s-db", group_id=101),
            SimpleNamespace(service_id="s-ai", group_id=102),
        ]
        ports = [
            SimpleNamespace(service_id="s-web", container_port=8080, protocol="http", is_outer_service=True),
            SimpleNamespace(service_id="s-db", container_port=5432, protocol="tcp", is_outer_service=False),
        ]
        domains = [
            SimpleNamespace(
                service_id="s-web",
                domain_name="api.example.com",
                certificate_id=5,
                protocol="https",
                domain_path="/v1",
                is_outer_service=True,
            ),
        ]
        deploy_start = datetime.datetime(2026, 12, 10, 8, 25, 0, tzinfo=datetime.timezone.utc)
        deploy_end = datetime.datetime(2026, 12, 10, 8, 30, 0, tzinfo=datetime.timezone.utc)
        events = [
            SimpleNamespace(
                ID=3, service_id="s-web", type="deploy", status="success", final_status="complete",
                start_time=deploy_start, end_time=deploy_end,
            ),
            SimpleNamespace(
                ID=2, service_id="s-db", type="stop", status="success", final_status="complete",
                start_time=deploy_start, end_time=deploy_end,
            ),
        ]

        with self._service_token_patch("eid-1"), \
                mock.patch("console.views.agent_aiops.Tenants.objects.filter", return_value=_FakeQuerySet([tenant])), \
                mock.patch("console.views.agent_aiops.TenantRegionInfo.objects.filter", return_value=_FakeQuerySet([tr])), \
                mock.patch("console.views.agent_aiops.TenantServiceInfo.objects.filter", return_value=_FakeQuerySet(services)), \
                mock.patch("console.views.agent_aiops.ServiceGroupRelation.objects.filter",
                           return_value=_FakeQuerySet(relations)), \
                mock.patch("console.views.agent_aiops.ServiceGroup.objects.filter", return_value=_FakeQuerySet(apps)), \
                mock.patch("console.views.agent_aiops.TenantServicesPort.objects.filter", return_value=_FakeQuerySet(ports)), \
                mock.patch("console.views.agent_aiops.ServiceDomain.objects.filter", return_value=_FakeQuerySet(domains)), \
                mock.patch("console.views.agent_aiops.ServiceEvent.objects.filter", return_value=_FakeQuerySet(events)), \
                mock.patch("console.views.agent_aiops.ServiceProbe.objects.filter",
                           return_value=_FakeQuerySet([SimpleNamespace(service_id="s-web", is_used=True)])), \
                mock.patch("console.views.agent_aiops.TenantServiceVolume.objects.filter",
                           return_value=_FakeQuerySet([SimpleNamespace(service_id="s-db", volume_type="local")])):
            response = self.resource_map_view(request)

        self.assertEqual(response.status_code, 200)
        bean = response.data["data"]["bean"]
        self.assertEqual(bean["enterprise_id"], "eid-1")
        self.assertEqual(bean["region_name"], "rg-1")
        by_sid = {item["service_id"]: item for item in bean["items"]}
        self.assertEqual(set(by_sid.keys()), {"s-web", "s-db", "s-ai"})

        self.assertEqual(by_sid["s-web"]["app_type_hint"], "web_api")
        self.assertEqual(by_sid["s-web"]["desired_status"], "running")
        self.assertEqual(by_sid["s-web"]["access_urls"], ["https://api.example.com/v1"])
        self.assertEqual(by_sid["s-web"]["recent_deploy_at"], "2026-12-10T08:30:00Z")
        self.assertEqual(by_sid["s-web"]["app_id"], 101)
        self.assertEqual(by_sid["s-web"]["team_alias"], "演示团队")
        self.assertEqual(by_sid["s-web"]["namespace"], "custom-k8s-ns")
        self.assertEqual(by_sid["s-web"]["has_probe"], True)
        self.assertEqual(by_sid["s-web"]["has_persistent_volume"], False)
        self.assertEqual(by_sid["s-db"]["has_persistent_volume"], True)

        self.assertEqual(by_sid["s-db"]["app_type_hint"], "stateful_worker")
        self.assertEqual(by_sid["s-db"]["desired_status"], "stopped")
        self.assertEqual(by_sid["s-db"]["access_urls"], [])

        self.assertEqual(by_sid["s-ai"]["app_type_hint"], "ai_model")
        self.assertEqual(by_sid["s-ai"]["desired_status"], "deploying")
        self.assertEqual(by_sid["s-ai"]["app_id"], 102)
        self.assertEqual({a["app_id"] for a in bean["apps"]}, {101, 102})

    def test_resource_map_returns_zero_component_apps_and_principal_user_ids(self):
        request = self.factory.get("/console/internal/aiops/resource-map?enterprise_id=eid-1&region_name=rg-1")
        force_authenticate(request, user=self._service_user("eid-1"), token="svc-token")

        tenant = SimpleNamespace(
            ID=10,
            tenant_id="tid-1",
            tenant_name="demo-team",
            tenant_alias="演示团队",
            namespace="custom-k8s-ns",
            enterprise_id="eid-1",
            creater=2,
            is_active=True,
        )
        tr = SimpleNamespace(tenant_id="tid-1", region_name="rg-1", service_status=1)
        empty_app = SimpleNamespace(
            ID=301,
            tenant_id="tid-1",
            region_name="rg-1",
            group_name="新建空应用",
            k8s_app="empty-app",
            username="alice",
            is_default=False,
        )
        users = [
            SimpleNamespace(user_id=88, nick_name="alice", real_name="Alice", enterprise_id="eid-1", is_active=True),
            SimpleNamespace(user_id=2, nick_name="team-owner", real_name="团队创建者", enterprise_id="eid-1", is_active=True),
        ]

        with self._service_token_patch("eid-1"), \
                mock.patch("console.views.agent_aiops.Tenants.objects.filter", return_value=_FakeQuerySet([tenant])), \
                mock.patch("console.views.agent_aiops.TenantRegionInfo.objects.filter", return_value=_FakeQuerySet([tr])), \
                mock.patch("console.views.agent_aiops.TenantServiceInfo.objects.filter", return_value=_FakeQuerySet([])), \
                mock.patch("console.views.agent_aiops.ServiceGroup.objects.filter", return_value=_FakeQuerySet([empty_app])), \
                mock.patch("console.views.agent_aiops.Users.objects.filter", return_value=_FakeQuerySet(users)):
            response = self.resource_map_view(request)

        self.assertEqual(response.status_code, 200)
        bean = response.data["data"]["bean"]
        self.assertEqual(bean["items"], [])
        self.assertEqual(len(bean["apps"]), 1)
        self.assertEqual(bean["apps"][0]["app_id"], 301)
        self.assertEqual(bean["apps"][0]["app_name"], "新建空应用")
        self.assertEqual(bean["apps"][0]["principal_user_id"], "88")
        self.assertEqual(bean["apps"][0]["principal_name"], "Alice")
        self.assertEqual(bean["apps"][0]["team_creator_user_id"], "2")
        self.assertEqual(bean["apps"][0]["component_count"], 0)

    def test_deploy_event_timestamp_timezone_and_active_cap(self):
        from console.views.agent_aiops import (
            _derive_desired_status,
            _format_iso_timestamp,
            _is_deploy_event,
        )

        # Config/update events must be recognized as deploy/rollout events
        for ev_type in ("callback-update", "vertical_upgrade", "modify_probe", "update_env", "scale"):
            self.assertTrue(_is_deploy_event(SimpleNamespace(type=ev_type)))

        # Naive CST timestamp must convert cleanly to UTC ISO-8601 ("Z")
        cst_tz = datetime.timezone(datetime.timedelta(hours=8))
        with mock.patch("console.views.agent_aiops._get_console_timezone", return_value=cst_tz):
            self.assertEqual(_format_iso_timestamp("2026-12-15 18:35:00"), "2026-12-15T10:35:00Z")
            self.assertEqual(
                _format_iso_timestamp(datetime.datetime(2026, 12, 15, 18, 35, 0)),
                "2026-12-15T10:35:00Z",
            )

        now_utc = datetime.datetime(2026, 12, 15, 10, 40, 0, tzinfo=datetime.timezone.utc)
        svc = SimpleNamespace(create_status="complete", min_node=1)
        # Fresh in-progress build (5m ago) -> deploying
        fresh_build = SimpleNamespace(
            type="build", status="", final_status="",
            start_time=now_utc - datetime.timedelta(minutes=5),
        )
        self.assertEqual(_derive_desired_status(svc, None, fresh_build, now_utc), "deploying")
        # Stale stuck event from 3 hours ago with empty final_status -> must NOT stay deploying forever
        stuck_build = SimpleNamespace(
            type="build", status="", final_status="",
            start_time=now_utc - datetime.timedelta(hours=3),
        )
        self.assertEqual(_derive_desired_status(svc, None, stuck_build, now_utc), "running")

    def test_team_members_resolves_enterprise_admin_and_can_write_flags(self):
        request = self.factory.get("/console/internal/aiops/team-members?enterprise_id=eid-1&team_name=demo-team")
        force_authenticate(request, user=self._service_user("eid-1"), token="svc-token")

        team = SimpleNamespace(ID=10, tenant_id="tid-1", tenant_name="demo-team", enterprise_id="eid-1", creater=2)
        ent_perms = [SimpleNamespace(user_id=1, enterprise_id="eid-1", identity="admin")]
        team_perms = [
            SimpleNamespace(user_id=1, tenant_id=10, identity=""),
            SimpleNamespace(user_id=2, tenant_id=10, identity="owner"),
            SimpleNamespace(user_id=3, tenant_id=10, identity="viewer"),
            SimpleNamespace(user_id=4, tenant_id=10, identity=""),
        ]
        users = [
            SimpleNamespace(user_id=1, nick_name="admin", email="admin@example.com", enterprise_id="eid-1",
                            is_active=True, sys_admin=False),
            SimpleNamespace(user_id=2, nick_name="owner", email="owner@example.com", enterprise_id="eid-1",
                            is_active=True, sys_admin=False),
            SimpleNamespace(user_id=3, nick_name="viewer", email="viewer@example.com", enterprise_id="eid-1",
                            is_active=True, sys_admin=False),
            SimpleNamespace(user_id=4, nick_name="dev", email="dev@example.com", enterprise_id="eid-1",
                            is_active=True, sys_admin=False),
        ]
        roles = [
            SimpleNamespace(ID=50, name="开发者", kind="team", kind_id="tid-1"),
            SimpleNamespace(ID=51, name="观察者", kind="team", kind_id="tid-1"),
        ]
        user_roles = [
            SimpleNamespace(user_id="3", role_id="51"),
            SimpleNamespace(user_id="4", role_id="50"),
        ]
        role_perms = [
            SimpleNamespace(role_id=50, perm_code=300003, app_id=-1),  # edit (write)
            SimpleNamespace(role_id=51, perm_code=300002, app_id=-1),  # describe (readonly)
        ]

        with self._service_token_patch("eid-1"), \
                mock.patch("console.views.agent_aiops.Tenants.objects.filter", return_value=_FakeQuerySet([team])), \
                mock.patch("console.views.agent_aiops.EnterpriseUserPerm.objects.filter",
                           return_value=_FakeQuerySet(ent_perms)), \
                mock.patch("console.views.agent_aiops.PermRelTenant.objects.filter",
                           return_value=_FakeQuerySet(team_perms)), \
                mock.patch("console.views.agent_aiops.Users.objects.filter", return_value=_FakeQuerySet(users)), \
                mock.patch("console.views.agent_aiops.RoleInfo.objects.filter", return_value=_FakeQuerySet(roles)), \
                mock.patch("console.views.agent_aiops.UserRole.objects.filter", return_value=_FakeQuerySet(user_roles)), \
                mock.patch("console.views.agent_aiops.RolePerms.objects.filter", return_value=_FakeQuerySet(role_perms)):
            response = self.team_members_view(request)

        self.assertEqual(response.status_code, 200)
        bean = response.data["data"]["bean"]
        self.assertEqual(bean["enterprise_id"], "eid-1")
        self.assertEqual(bean["team_name"], "demo-team")
        by_uid = {item["user_id"]: item for item in bean["items"]}

        self.assertEqual(by_uid[1]["is_enterprise_admin"], True)
        self.assertEqual(by_uid[1]["can_write"], True)
        self.assertEqual(by_uid[2]["is_enterprise_admin"], False)
        self.assertEqual(by_uid[2]["can_write"], True)
        self.assertEqual(by_uid[3]["is_enterprise_admin"], False)
        self.assertEqual(by_uid[3]["can_write"], False)
        self.assertEqual(by_uid[4]["is_enterprise_admin"], False)
        self.assertEqual(by_uid[4]["can_write"], True)

    def test_team_members_app_id_and_user_id_check_includes_enterprise_admin(self):
        request = self.factory.get("/console/internal/aiops/team-members?enterprise_id=eid-1&app_id=101&user_id=9")
        force_authenticate(request, user=self._service_user("eid-1"), token="svc-token")

        app = SimpleNamespace(ID=101, tenant_id="tid-1")
        team = SimpleNamespace(ID=10, tenant_id="tid-1", tenant_name="demo-team", enterprise_id="eid-1", creater=2)
        ent_perms = [SimpleNamespace(user_id=9, enterprise_id="eid-1", identity="admin")]
        ent_admin_user = SimpleNamespace(
            user_id=9, nick_name="ent-admin", email="ent@example.com", enterprise_id="eid-1", is_active=True, sys_admin=False
        )

        with self._service_token_patch("eid-1"), \
                mock.patch("console.views.agent_aiops.ServiceGroup.objects.filter", return_value=_FakeQuerySet([app])), \
                mock.patch("console.views.agent_aiops.Tenants.objects.filter", return_value=_FakeQuerySet([team])), \
                mock.patch("console.views.agent_aiops.EnterpriseUserPerm.objects.filter",
                           return_value=_FakeQuerySet(ent_perms)), \
                mock.patch("console.views.agent_aiops.PermRelTenant.objects.filter", return_value=_FakeQuerySet([])), \
                mock.patch("console.views.agent_aiops.Users.objects.filter", return_value=_FakeQuerySet([ent_admin_user])), \
                mock.patch("console.views.agent_aiops.RoleInfo.objects.filter", return_value=_FakeQuerySet([])):
            response = self.team_members_view(request)

        self.assertEqual(response.status_code, 200)
        bean = response.data["data"]["bean"]
        self.assertEqual(bean["team_name"], "demo-team")
        self.assertEqual(bean["items"], [{
            "user_id": 9,
            "username": "ent-admin",
            "nick_name": "ent-admin",
            "email": "ent@example.com",
            "is_enterprise_admin": True,
            "can_write": True,
        }])


class AgentAIOpsMCPToolsTests(SimpleTestCase):
    @staticmethod
    def _user(is_admin=False):
        return SimpleNamespace(user_id=2, enterprise_id="eid-1", nick_name="alice", is_enterprise_admin=is_admin)

    @staticmethod
    def _team():
        return SimpleNamespace(tenant_name="team-1", tenant_id="tid-1", enterprise_id="eid-1")

    @staticmethod
    def _app():
        return SimpleNamespace(ID=42, region_name="rg-1")

    def test_both_new_mcp_tools_are_registered_and_classified_readonly(self):
        names = {tool["name"] for tool in mcp_query_service.list_tools(self._user(is_admin=False))}
        self.assertIn("rainbond_get_app_evidence_bundle", names)
        self.assertIn("rainbond_get_app_observability_capabilities", names)

        for tool_name in ("rainbond_get_app_evidence_bundle", "rainbond_get_app_observability_capabilities"):
            spec = classify_tool(tool_name, {})
            self.assertEqual(spec.operation_class, "read")
            self.assertEqual(spec.risk, "none")

    def test_get_app_evidence_bundle_aggregates_and_tolerates_partial_failures(self):
        user = self._user()
        svc_ok = SimpleNamespace(service_id="svc-ok", service_cname="web", k8s_component_name="web")
        svc_bad = SimpleNamespace(service_id="svc-bad", service_cname="worker", k8s_component_name="worker")

        health = {
            "team_name": "team-1",
            "region_name": "rg-1",
            "app_id": 42,
            "app_status": "part_running",
            "components": [
                {"service_id": "svc-ok", "name": "web", "status": "running", "critical_blocker": None},
                {"service_id": "svc-bad", "name": "worker", "status": "abnormal", "critical_blocker": "crash_loop"},
            ],
            "total": 2,
        }

        with mock.patch.object(mcp_query_service, "_get_team_app_context", return_value=(self._team(), self._app())), \
                mock.patch.object(mcp_query_service, "get_app_health_overview", return_value=health), \
                mock.patch.object(mcp_query_service, "get_component_pods",
                                  return_value={"items": [{"pod_name": "worker-0", "pod_status": "CrashLoopBackOff"}]}), \
                mock.patch.object(mcp_query_service, "get_component_logs",
                                  side_effect=RuntimeError("container not started")), \
                mock.patch.object(mcp_query_service, "get_component_events",
                                  return_value={"events": [{"event_id": "ev-1", "type": "deploy"}]}), \
                mock.patch.object(mcp_query_service, "query_app_upgrade_records",
                                  side_effect=RuntimeError("upgrade store timeout")), \
                mock.patch("console.services.mcp_query_service.group_service.get_group_services",
                           return_value=[svc_ok, svc_bad]), \
                mock.patch("console.services.mcp_query_service.domain_service.get_component_access_infos",
                           side_effect=[["https://shop.example.com"], []]):
            result = mcp_query_service.call_tool(
                user,
                "rainbond_get_app_evidence_bundle",
                {
                    "team_name": "team-1",
                    "region_name": "rg-1",
                    "app_id": 42,
                    "log_lines": 500,  # should be clamped to 200
                    "window_minutes": 30,
                },
            )

        self.assertEqual(result["app_id"], 42)
        self.assertEqual(result["log_lines"], 200)
        self.assertEqual(result["window_minutes"], 30)
        self.assertEqual(len(result["abnormal_components"]), 1)
        self.assertEqual(result["abnormal_components"][0]["service_id"], "svc-bad")
        self.assertEqual(result["pods"]["svc-bad"][0]["pod_name"], "worker-0")
        self.assertEqual(result["events"]["svc-bad"][0]["event_id"], "ev-1")
        self.assertEqual(result["access_urls"], ["https://shop.example.com"])
        self.assertEqual(result["upgrade_records"], [])
        self.assertTrue(any("component_logs:svc-bad" in gap for gap in result["coverage_gaps"]))
        self.assertTrue(any("app_upgrade_records" in gap for gap in result["coverage_gaps"]))
        self.assertTrue(len(result["facts"]) >= 1)
        self.assertEqual(result["component_config"]["service_id"], "svc-bad")
        self.assertIn("build_diagnostics", result)
        self.assertIn("gateway_diagnostics", result)

    def test_get_app_evidence_bundle_extracts_real_probe_snapshot_and_build_failure(self):
        user = self._user()
        svc_bad = SimpleNamespace(
            service_id="svc-bad",
            service_cname="order-api",
            k8s_component_name="order-api",
            min_memory=2048,
            min_cpu=1000,
            min_node=2,
        )
        fake_probe = {
            "probe_id": "prb-1",
            "mode": "readiness",
            "scheme": "http",
            "path": "/healthz",
            "port": 8080,
            "initial_delay_second": 15,
            "period_second": 5,
            "timeout_second": 3,
            "failure_threshold": 3,
            "success_threshold": 1,
            "is_used": True,
        }
        health = {
            "team_name": "team-1",
            "region_name": "rg-1",
            "app_id": 42,
            "app_status": "abnormal",
            "components": [
                {"service_id": "svc-bad", "name": "order-api", "status": "abnormal", "critical_blocker": "probe_failed"},
            ],
            "total": 1,
        }
        failed_events = {
            "events": [{
                "type": "build",
                "status": "failure",
                "message": "pull base image timeout",
                "start_time": "2026-12-15T10:00:00",
            }],
        }
        port_items = [
            SimpleNamespace(container_port=8080, protocol="http", is_outer_service=True, is_inner_service=True),
        ]
        with mock.patch.object(mcp_query_service, "_get_team_app_context", return_value=(self._team(), self._app())), \
                mock.patch.object(mcp_query_service, "_get_service_in_team_app", return_value=svc_bad), \
                mock.patch.object(mcp_query_service, "get_app_health_overview", return_value=health), \
                mock.patch.object(mcp_query_service, "get_component_pods", return_value={"items": []}), \
                mock.patch.object(mcp_query_service, "get_component_logs", return_value={"items": ["Starting server..."]}), \
                mock.patch.object(mcp_query_service, "get_component_events", return_value=failed_events), \
                mock.patch.object(mcp_query_service, "query_app_upgrade_records", return_value={"items": []}), \
                mock.patch("console.services.mcp_query_service.domain_service.get_component_access_infos",
                           return_value=["https://order.example.com"]), \
                mock.patch("console.services.mcp_query_service.probe_service.get_service_probe",
                           return_value=(200, "ok", fake_probe)), \
                mock.patch.object(mcp_query_service, "_serialize_model_item", side_effect=lambda x: x), \
                mock.patch("console.services.mcp_query_service.port_service.get_service_ports",
                           return_value=port_items), \
                mock.patch("console.services.mcp_query_service.app_version_service.list_snapshot_versions",
                           return_value=[{"version_id": 77, "version": "1.2.0"}]):
            result = mcp_query_service.call_tool(
                user,
                "rainbond_get_app_evidence_bundle",
                {"team_name": "team-1", "region_name": "rg-1", "app_id": 42, "service_id": "svc-bad"},
            )

        self.assertEqual(result["component_config"]["container_memory"], 2048)
        self.assertEqual(result["component_config"]["probe"]["port"], 8080)
        self.assertEqual(result["component_config"]["probe"]["initial_delay_second"], 15)
        self.assertEqual(result["latest_snapshot_version_id"], 77)
        self.assertEqual(result["latest_snapshot_version_name"], "1.2.0")
        self.assertEqual(result["build_diagnostics"]["has_failed_event"], True)
        self.assertIn("pull base image timeout", result["build_diagnostics"]["message"])
        self.assertEqual(result["gateway_diagnostics"]["outer_ports_count"], 1)

    def test_get_app_observability_capabilities_detects_plugins_and_probe_urls(self):
        user = self._user()
        svc = SimpleNamespace(service_id="svc-web")
        installed_plugins = [
            {"name": "rainbond-observability-ARM64", "status": "RUNNING"},
            {"name": "rainbond-enterprise-logs", "status": "RUNNING"},
            {"name": "rainbond-enterprise-alarm", "status": "CLOSED"},
            {"name": "rainbond-ai-engine", "status": "RUNNING"},
        ]

        with mock.patch.object(mcp_query_service, "_get_team_app_context", return_value=(self._team(), self._app())), \
                mock.patch("console.services.mcp_query_service.platform_plugin_service.list_installed_platform_plugins",
                           return_value=installed_plugins), \
                mock.patch("console.services.mcp_query_service.group_service.get_group_services", return_value=[svc]), \
                mock.patch("console.services.mcp_query_service.domain_service.get_component_access_infos",
                           return_value=["https://app.example.com", "10.0.0.1:30001"]):
            result = mcp_query_service.call_tool(
                user,
                "rainbond_get_app_observability_capabilities",
                {
                    "team_name": "team-1",
                    "region_name": "rg-1",
                    "app_id": 42,
                },
            )

        self.assertIs(result["kube_watch"], True)
        self.assertIs(result["container_logs"], True)
        self.assertIs(result["delivery_url_probe"], True)
        self.assertEqual(result["probe_urls"], ["https://app.example.com"])
        self.assertIs(result["gateway_monitoring_plugin"], True)
        self.assertIs(result["centralized_logs_plugin"], True)
        self.assertIs(result["monitor_alarm_plugin"], False)
        self.assertIs(result["ai_engine_plugin"], True)
        self.assertIn("gateway_monitoring_plugin", result["coverage_items"])
        self.assertIn("delivery_url_probe", result["coverage_items"])
        self.assertTrue(any("monitor_alarm_plugin_not_running" in gap for gap in result["coverage_gaps"]))

    def test_get_app_observability_capabilities_degrades_gracefully_on_plugin_error(self):
        user = self._user()
        with mock.patch.object(mcp_query_service, "_get_team_context", return_value=self._team()), \
                mock.patch.object(mcp_query_service, "_get_region_by_name_context", return_value=SimpleNamespace()), \
                mock.patch("console.services.mcp_query_service.platform_plugin_service.list_installed_platform_plugins",
                           side_effect=RuntimeError("region api unavailable")):
            result = mcp_query_service.call_tool(
                user,
                "rainbond_get_app_observability_capabilities",
                {
                    "team_name": "team-1",
                    "region_name": "rg-1",
                },
            )

        self.assertIs(result["kube_watch"], True)
        self.assertIs(result["container_logs"], True)
        self.assertIs(result["delivery_url_probe"], False)
        self.assertEqual(result["probe_urls"], [])
        self.assertIs(result["gateway_monitoring_plugin"], False)
        self.assertTrue(any("platform_plugins" in gap for gap in result["coverage_gaps"]))
