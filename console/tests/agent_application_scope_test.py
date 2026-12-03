from types import SimpleNamespace
import unittest

from console.services.agent_scope import application_scope


class AgentApplicationScopeTests(unittest.TestCase):
    def setUp(self):
        self.team = SimpleNamespace(tenant_id="t", tenant_name="team", enterprise_id="e")
        self.app = SimpleNamespace(ID=12, tenant_id="t", region_name="region", group_name="Orders")

    def test_returns_canonical_identifiers_without_a_region_api_call(self):
        scope = application_scope(self.team, "region", self.app)
        self.assertEqual(scope["team_id"], "t")
        self.assertEqual(scope["app_id"], "12")
        self.assertEqual(scope["enterprise_id"], "e")

    def test_rejects_an_app_from_another_team_or_region(self):
        with self.assertRaises(ValueError):
            application_scope(self.team, "other", self.app)
        self.app.tenant_id = "foreign"
        with self.assertRaises(ValueError):
            application_scope(self.team, "region", self.app)

    def test_uses_resolved_component_identity_and_checks_its_team_and_region(self):
        component = SimpleNamespace(service_id="actual-service", tenant_id="t", service_region="region")
        self.assertEqual(application_scope(self.team, "region", self.app, component)["component_id"], "actual-service")
        component.service_region = "other"
        with self.assertRaises(ValueError):
            application_scope(self.team, "region", self.app, component)
