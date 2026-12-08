import os
from types import SimpleNamespace
from unittest import TestCase, mock

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.test_settings")
import django  # noqa: E402
django.setup()

from console.exception.main import AbortRequest, NoPermissionsError  # noqa: E402
from console.views.tcp_traffic_policy import TCPTrafficPolicyView  # noqa: E402


# capability_id: console.gateway.tcp-traffic-policy
class TCPTrafficPolicyTests(TestCase):
    def setUp(self):
        self.view = TCPTrafficPolicyView()
        self.view.tenant = SimpleNamespace(tenant_id="team-id")
        self.view.tenant_name = "team"
        self.view.region_name = "region"
        self.view.user_perms = [410003, 321003]

    def request(self, body=None, app_id=""):
        return SimpleNamespace(data=body if body is not None else {"externalTrafficPolicy": "Local"},
                               query_params={"appID": app_id})

    @mock.patch("console.views.tcp_traffic_policy.region_api.post_proxy")
    def test_team_setting_forwards_policy_and_result(self, upstream):
        upstream.return_value = {"bean": {"externalTrafficPolicy": "Local", "policyApplied": True}}
        response = self.view.post(self.request(), name="example-30005")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["bean"]["externalTrafficPolicy"], "Local")
        args = upstream.call_args.args
        self.assertEqual(args[0], "region")
        self.assertIn("/gateway/team/routes/tcp/example-30005/traffic-policy", args[1])
        self.assertEqual(args[2], {"externalTrafficPolicy": "Local"})

    @mock.patch("console.views.tcp_traffic_policy.region_api.post_proxy")
    def test_invalid_policy_and_missing_permission_do_not_reach_region(self, upstream):
        for body in [{}, {"externalTrafficPolicy": None}, {"externalTrafficPolicy": "local"}, [],
                     {"externalTrafficPolicy": True}]:
            with self.subTest(body=body), self.assertRaises(AbortRequest):
                self.view.post(self.request(body), name="example-30005")
        self.view.user_perms = []
        with self.assertRaises(NoPermissionsError):
            self.view.post(self.request(), name="example-30005")
        upstream.assert_not_called()

    @mock.patch("console.views.tcp_traffic_policy.region_api.post_proxy")
    @mock.patch("console.views.tcp_traffic_policy.group_repo.get_group_by_pk", return_value=None)
    def test_foreign_application_is_rejected(self, group, upstream):
        with self.assertRaises(AbortRequest):
            self.view.post(self.request(app_id="9"), name="example-30005")
        group.assert_called_once_with("team-id", "region", "9")
        upstream.assert_not_called()

    @mock.patch("console.views.tcp_traffic_policy.region_api.post_proxy",
                side_effect=RuntimeError("policy saved but not applied"))
    def test_upstream_failure_is_not_reported_as_success(self, upstream):
        with self.assertRaisesRegex(RuntimeError, "not applied"):
            self.view.post(self.request(), name="example-30005")

    @mock.patch("console.views.tcp_traffic_policy.region_api.post_proxy")
    def test_saved_but_not_applied_survives_console_error_mapping(self, upstream):
        from console.views.tcp_traffic_policy import region_api
        upstream.side_effect = region_api.CallApiError(
            "fixture", "/policy", "POST", SimpleNamespace(status=503), {"msg": "policy saved but not applied"})
        with self.assertRaises(AbortRequest) as raised:
            self.view.post(self.request(), name="example-30005")
        self.assertEqual(raised.exception.status_code, 503)
        self.assertIn("配置已保存，尚未生效", raised.exception.msg_show)

    def test_generic_alias_cannot_bypass_policy_endpoint(self):
        from console.views.tcp_traffic_policy import guard_tcp_policy_proxy
        request = self.request()
        request.path = "/console/api-gateway/v1/team/routes/tcp/example/traffic-policy/extra"
        with self.assertRaises(AbortRequest):
            guard_tcp_policy_proxy(request)

    @mock.patch("console.views.tcp_traffic_policy.region_app_repo.get_region_app_id", return_value="region-app")
    @mock.patch("console.views.tcp_traffic_policy.group_repo.get_group_by_pk", return_value=object())
    @mock.patch("console.views.tcp_traffic_policy.region_api.post_proxy")
    def test_application_scope_is_translated_for_region_validation(self, upstream, group, region_app):
        upstream.return_value = {"bean": {"externalTrafficPolicy": "Cluster"}}
        self.view.post(self.request({"externalTrafficPolicy": "Cluster"}, app_id="9"), name="example-30005")
        self.assertIn("appID=region-app", upstream.call_args.args[1])

    @mock.patch("console.views.app_manage.region_services.get_region_tcpdomain", return_value="192.0.2.10")
    @mock.patch("console.views.app_manage.group_service_relation_repo.get_relation_by_tenant_id", return_value=[])
    @mock.patch("console.views.app_manage.port_repo.get_tenant_services")
    @mock.patch("console.views.app_manage.service_repo.get_service_by_tenant")
    def test_creation_options_include_vm_policy_capability(self, components, ports, relations, domain):
        from console.views.app_manage import AppsPorConsoletView
        components.return_value = [SimpleNamespace(
            service_id="component", service_cname="Example", extend_method="vm", namespace="internal",
            service_alias="example", is_third_party=lambda: False)]
        ports.return_value = [SimpleNamespace(is_inner_service=True, container_port=9870,
                                              k8s_service_name="example", service_id="component")]
        view = AppsPorConsoletView()
        view.team = SimpleNamespace(tenant_id="team-id", namespace="team-ns")
        view.region_name = "region"
        response = view.get(SimpleNamespace(GET={}))
        option = response.data["data"]["bean"]["ports"][0]
        self.assertEqual(option["extend_method"], "vm")
        self.assertTrue(option["traffic_policy_supported"])
