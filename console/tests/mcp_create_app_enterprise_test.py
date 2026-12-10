"""Exercise MCP app creation source with synthetic contexts and no Django imports."""
import ast
import builtins
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[2]


class FixtureServiceError(Exception):
    def __init__(self, msg="", msg_show="", status_code=400, error_code=None, details=None):
        super().__init__(msg)
        self.msg = msg
        self.msg_show = msg_show
        self.status_code = status_code
        self.error_code = error_code
        self.details = details


class FixtureGroup:
    def __init__(self, **values):
        self.__dict__.update(values)
        self.ID = self.app_id = 34

    def save(self):
        pass

    def to_dict(self):
        return dict(self.__dict__)


def fixture_import(name, *args, **kwargs):
    if name == "__future__":
        return builtins.__import__(name, *args, **kwargs)
    raise AssertionError("production imports are prohibited in this fixture")


def source_class(path, name, methods, scope):
    tree = ast.parse((ROOT / path).read_text())
    original = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name)
    selected = [node for node in original.body if isinstance(node, ast.FunctionDef) and node.name in methods]
    for node in selected:
        node.decorator_list = []
    isolated = ast.ClassDef(name=name, bases=[], keywords=[], body=selected, decorator_list=[])
    module = ast.Module(body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), isolated
    ], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), str(ROOT / path), "exec"), scope)
    return scope[name]


class MCPCreateAppEnterpriseTests(unittest.TestCase):
    # capability_id: console.app.create
    def setUp(self):
        self.team = SimpleNamespace(tenant_id="target-team", tenant_name="target", enterprise_id="target-enterprise")
        self.user = SimpleNamespace(enterprise_id="target-enterprise")
        self.region_api = SimpleNamespace(create_application=Mock(return_value={
            "app_id": "region-app", "k8s_app": "target-app"
        }))
        self.group_repo = SimpleNamespace(create=Mock())
        self.scope = {
            "__builtins__": dict(vars(builtins), __import__=fixture_import),
            "ServiceHandleException": FixtureServiceError,
            "AbortRequest": ValueError,
            "ServiceGroup": FixtureGroup,
            "datetime": datetime,
            "AppType": SimpleNamespace(rainbond=SimpleNamespace(name="rainbond"), helm=SimpleNamespace(name="helm")),
            "GovernanceModeEnum": SimpleNamespace(KUBERNETES_NATIVE_SERVICE=SimpleNamespace(name="native")),
            "group_repo": self.group_repo,
            "telemetry_service": SimpleNamespace(track_app_created=Mock()),
            "region_api": self.region_api,
            "region_app_repo": SimpleNamespace(create=Mock()),
        }
        group_type = source_class("console/services/group_service.py", "GroupService",
                                  {"create_app", "create_region_app"}, self.scope)
        self.groups = group_type()
        self.groups.check_app_name = Mock()
        self.scope["group_service"] = self.groups
        mcp_type = source_class("console/services/mcp_query_service.py", "MCPQueryService",
                                {"create_app", "_create_app_with_mcp_error_details"}, self.scope)
        self.service = mcp_type()
        self.service._get_team_context = Mock(return_value=self.team)
        self.service._get_region_by_name_context = Mock(return_value=object())
        self.service._require_string = lambda arguments, name: arguments[name]
        self.service._get_username = lambda user: "actor"
        self.service._generate_k8s_app = Mock(return_value="generated-app")
        self.details = {"field": "app_name", "reason": "duplicate", "retryable": False}
        self.service._build_create_app_error_details = Mock(return_value=self.details)

    def create(self, **overrides):
        arguments = {"team_name": "target", "region_name": "region", "app_name": "target-app", "k8s_app": "target-app"}
        arguments.update(overrides)
        return self.service.create_app(self.user, arguments)

    def creation_body(self):
        return self.region_api.create_application.call_args.args[2]

    def test_same_enterprise_reaches_region_creation_body(self):
        self.create()
        self.assertEqual(self.creation_body()["eid"], self.team.enterprise_id)
        self.service._get_team_context.assert_called_once_with(self.user, "target")
        self.service._get_region_by_name_context.assert_called_once_with(self.user, "region")

    def test_authorized_target_team_identity_wins_over_actor_and_untrusted_arguments(self):
        self.user.enterprise_id = "actor-enterprise"
        self.create(eid="caller-enterprise", enterprise_id="caller-enterprise")
        self.assertEqual(self.creation_body()["eid"], "target-enterprise")

    def test_missing_target_enterprise_fails_before_name_generation_or_any_create(self):
        invalid_teams = [
            SimpleNamespace(tenant_id="target-team", tenant_name="target"),
            *[SimpleNamespace(tenant_id="target-team", tenant_name="target", enterprise_id=value)
              for value in (None, "", " \t", 7)],
        ]
        for team in invalid_teams:
            with self.subTest(team_fields=tuple(vars(team))):
                self.service._get_team_context.return_value = team
                with self.assertRaises(FixtureServiceError) as raised:
                    self.create(k8s_app="")
                self.assertEqual(raised.exception.status_code, 400)
                self.assertEqual(raised.exception.msg, "team enterprise id unavailable")
                self.assertEqual(raised.exception.msg_show, "团队企业归属信息缺失，无法创建应用")
        self.service._generate_k8s_app.assert_not_called()
        self.groups.check_app_name.assert_not_called()
        self.group_repo.create.assert_not_called()
        self.region_api.create_application.assert_not_called()

    def test_original_service_error_wrapping_is_preserved(self):
        original = FixtureServiceError(msg="duplicate", msg_show="fixed duplicate", status_code=409, error_code=11011)
        self.groups.create_app = Mock(side_effect=original)
        with self.assertRaises(FixtureServiceError) as raised:
            self.create()
        error = raised.exception
        self.assertEqual((error.msg, error.msg_show, error.status_code, error.error_code),
                         (original.msg, original.msg_show, original.status_code, original.error_code))
        self.assertIs(error.details, self.details)
        self.groups.create_app.assert_called_once()
        self.assertEqual(self.groups.create_app.call_args.kwargs["eid"], self.team.enterprise_id)

    def test_generated_name_retry_keeps_the_same_explicit_target_identity(self):
        self.details.update(field="k8s_app")
        self.service._generate_k8s_app.side_effect = ["generated-app", "generated-app-retry"]
        self.groups.create_app = Mock(side_effect=[FixtureServiceError(msg="duplicate"), {"app_id": 34}])
        self.assertEqual(self.create(k8s_app=""), {"app_id": 34})
        self.assertEqual(self.groups.create_app.call_count, 2)
        self.assertEqual([call.kwargs["eid"] for call in self.groups.create_app.call_args_list],
                         [self.team.enterprise_id, self.team.enterprise_id])
        self.assertEqual([call.kwargs["k8s_app"] for call in self.groups.create_app.call_args_list],
                         ["generated-app", "generated-app-retry"])

    def test_other_helper_callers_keep_omitted_eid_keyword_and_legacy_default(self):
        create = Mock(wraps=self.groups.create_app)
        self.groups.create_app = create
        self.service._create_app_with_mcp_error_details(self.team, "region", "copy", "", "actor", k8s_app="copy")
        self.assertNotIn("eid", create.call_args.kwargs)
        self.assertEqual(self.creation_body()["eid"], "")

    def test_team_access_failure_stops_before_creation(self):
        denial = FixtureServiceError(msg="denied", status_code=403)
        self.service._get_team_context.side_effect = denial
        with self.assertRaises(FixtureServiceError) as raised:
            self.create()
        self.assertIs(raised.exception, denial)
        self.service._get_region_by_name_context.assert_not_called()
        self.group_repo.create.assert_not_called()
        self.region_api.create_application.assert_not_called()


if __name__ == "__main__":
    unittest.main()
