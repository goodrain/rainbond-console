"""Exercise the formal install and upgrade hooks without settings, database or deployment."""
import ast
from contextlib import nullcontext
from pathlib import Path
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


class _Denial(Exception):
    pass


class _RetirementConflict(Exception):
    pass


class _CoordinationUnavailable(Exception):
    pass


class AlarmSSOLifecycleTests(unittest.TestCase):
    def _fixture(self):
        timeline = []
        sync = SimpleNamespace(
            reconcile=Mock(side_effect=lambda *args, **kwargs: timeline.append('prepare'))
        )
        sync_mod = ModuleType('console.services.rbd_plugin_sync_service')
        sync_mod.rbd_plugin_sync_service = sync
        sync_mod._RBDPluginSyncError = _Denial

        retirement_mod = ModuleType('console.services.cleanup_retirement')
        retirement_mod.lock_template_use = lambda *a, **kw: nullcontext()
        retirement_mod.RetirementConflict = _RetirementConflict

        coord_mod = ModuleType('console.services.cleanup_coordination')
        coord_mod.CoordinationUnavailable = _CoordinationUnavailable

        manager = SimpleNamespace(
            tenant=SimpleNamespace(tenant_id='tenant-1', tenant_name='team-1', enterprise_id='eid-1'),
            region=SimpleNamespace(region_name='rainbond'),
            region_name='rainbond',
            app=SimpleNamespace(ID=7),
            app_model_key='model-1',
            version='2.6.0',
            install_from_cloud=True,
            record=SimpleNamespace(ID=1, status=1),
            app_template={
                'platform_plugin': {
                    'plugin_id': 'rainbond-enterprise-alarm'
                },
                'annotations': {
                    'rainbond.io/alarm-host-sso-protocol': '1'
                }
            },
            is_deploy=True,
            install_plugins=Mock(),
            sync_new_app=Mock(),
            save_new_app=Mock(side_effect=lambda: timeline.append('save')),
            create_service_tcp_domains=Mock(),
            _install_deploy=Mock(side_effect=lambda: timeline.append('deploy')),
            _save_app=Mock(side_effect=lambda: timeline.append('save')),
            _deploy=Mock(side_effect=lambda record: timeline.append('deploy')),
            _update_upgrade_record=Mock(),
            rollback=Mock(),
        )
        return SimpleNamespace(
            timeline=timeline,
            sync=sync,
            denial=_Denial,
            manager=manager,
            modules={
                'console.services.rbd_plugin_sync_service': sync_mod,
                'console.services.cleanup_retirement': retirement_mod,
                'console.services.cleanup_coordination': coord_mod,
            },
        )

    def _load_method(self, name):
        path = Path(__file__).resolve().parents[1] / 'services/market_app/app_upgrade.py'
        cls = next(node for node in ast.parse(path.read_text()).body if isinstance(node, ast.ClassDef))
        method = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name)
        method.returns = None
        record_model = SimpleNamespace(objects=SimpleNamespace(filter=Mock(return_value=SimpleNamespace(update=Mock()))))
        scope = {
            'logger': Mock(),
            'ServiceHandleException': Exception,
            'AppUpgradeRecord': record_model,
            'UpgradeStatus': SimpleNamespace(
                UPGRADING=SimpleNamespace(value=1),
                UPGRADE_FAILED=SimpleNamespace(value=8),
                UPGRADED=SimpleNamespace(value=2),
            ),
        }
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), 'exec'), scope)
        return scope[name]

    def _run_upgrade(self, fixture):
        upgrade_fn = self._load_method('upgrade')
        with patch.dict('sys.modules', fixture.modules):
            upgrade_fn(fixture.manager)

    def test_first_install_prepares_alarm_before_any_pod_starts(self):
        fixture = self._fixture()
        install_fn = self._load_method('install')
        with patch.dict('sys.modules', fixture.modules):
            install_fn(fixture.manager)
        self.assertEqual(fixture.timeline, ['save', 'prepare', 'deploy'])
        fixture.sync.reconcile.assert_called_once_with(
            fixture.manager.tenant, fixture.manager.region, fixture.manager.app_template, 7
        )

    def test_formal_upgrade_prepares_alarm_instance_before_deployment(self):
        fixture = self._fixture()
        self._run_upgrade(fixture)
        self.assertEqual(fixture.timeline, ['save', 'prepare', 'deploy'])
        fixture.sync.reconcile.assert_called_once_with(
            fixture.manager.tenant, fixture.manager.region, fixture.manager.app_template, 7
        )

    def test_unsupported_authority_stops_formal_upgrade_before_deployment(self):
        fixture = self._fixture()
        fixture.sync.reconcile.side_effect = fixture.denial('fixed unsupported authority')
        with self.assertRaises(fixture.denial):
            self._run_upgrade(fixture)
        fixture.manager._deploy.assert_not_called()

    def test_legacy_alarm_without_capability_retains_existing_lifecycle(self):
        fixture = self._fixture()
        fixture.manager.app_template.pop('annotations')
        self._run_upgrade(fixture)
        self.assertEqual(fixture.timeline, ['save', 'deploy'])
        fixture.sync.reconcile.assert_not_called()
