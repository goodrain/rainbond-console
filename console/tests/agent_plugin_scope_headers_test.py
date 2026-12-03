import unittest

from console.utils.plugin_identity import agent_plugin_scope_headers


class AgentPluginScopeHeadersTests(unittest.TestCase):
    def test_agent_architectures_use_the_proxy_route_region(self):
        for name in ("rainbond-agent", "rainbond-agent-AMD64", "rainbond-agent-ARM64"):
            metadata = {"HTTP_X_RAINBOND_PLUGIN_REGION": "client-controlled"}
            metadata.update(agent_plugin_scope_headers(name, "installed-region"))
            self.assertEqual(metadata["HTTP_X_RAINBOND_PLUGIN_REGION"], "installed-region")

    def test_retired_and_other_plugins_do_not_receive_agent_identity(self):
        for name in ("rainbond-copilot", "rainbond-agent-other", "other-plugin"):
            self.assertEqual(agent_plugin_scope_headers(name, "region"), {})
