"""Connection variables must use Rainbond's managed component-port endpoints."""
from types import SimpleNamespace
from unittest import TestCase, mock

from kubeblocks_cluster_validation_test import KubeBlocksService
from console.exception.main import ServiceHandleException


class KubeBlocksServiceAliasTests(TestCase):
    def setUp(self):
        self.adapter = KubeBlocksService()
        self.adapter.env_service = mock.Mock()
        self.adapter.env_service.add_service_env_var.return_value = (200, '', None)
        self.adapter.port_service = mock.Mock()
        self.component = SimpleNamespace(service_id='database', service_alias='grrestored')
        self.bindings = []
        self.adapter.port_service.get_service_ports.side_effect = lambda service: self.bindings
        self.adapter.port_service.get_port_variables.side_effect = self.variables

    @staticmethod
    def variables(tenant, service, port):
        return {
            'environment': [
                {
                    'name': port.port_alias.upper() + '_HOST',
                    'value': port.k8s_service_name
                },
                {
                    'name': port.port_alias.upper() + '_PORT',
                    'value': str(port.mapping_port)
                },
            ]
        }

    def binding(self, number, alias, host='grrestored', enabled=True):
        port = SimpleNamespace(container_port=number,
                               mapping_port=number,
                               port_alias=alias,
                               k8s_service_name=host,
                               is_inner_service=enabled)
        self.bindings.append(port)
        return port

    def inject(self, engine, ports):
        self.adapter._add_database_env_vars(
            SimpleNamespace(),
            mock.Mock(),
            'region',
            self.component,
            database_type=engine,
            connect_ctx={'connect_infos': [{
                'auth_type': 'none',
                'host': 'engine-native.team.svc',
                'ports': ports
            }]})
        return {
            call.kwargs['attr_name']: call.kwargs['attr_value']
            for call in self.adapter.env_service.add_service_env_var.call_args_list
        }

    def test_all_five_engines_reuse_platform_port_bindings(self):
        for engine, number, protocol in [('mongodb', 27017, 'tcp'), ('kafka', 9092, 'tcp'), ('elasticsearch', 9200, 'http'),
                                         ('minio', 9000, 'http'), ('clickhouse', 9000, 'tcp')]:
            with self.subTest(engine=engine):
                self.adapter.env_service.reset_mock()
                self.bindings.clear()
                self.binding(number, engine)
                envs = self.inject(engine, [{'name': engine, 'port': number, 'protocol': protocol}])
                self.assertNotIn(engine.upper() + '_HOST', envs)
                self.assertNotIn(engine.upper() + '_PORT', envs)
                address = 'grrestored:' + str(number)
                self.assertEqual(envs[engine.upper() + '_ENDPOINT'],
                                 protocol + '://' + address if protocol in ('http', 'https') else address)
                self.assertFalse(any('engine-native' in str(value) for value in envs.values()))
                if engine == 'kafka':
                    self.assertEqual(envs['KAFKA_BOOTSTRAP_SERVERS'], address)

    def test_missing_platform_port_fails_before_injecting_any_variables(self):
        with self.assertRaises(ServiceHandleException):
            self.inject('clickhouse', [{'name': 'clickhouse', 'port': 9000, 'protocol': 'tcp'}])
        self.adapter.env_service.add_service_env_var.assert_not_called()

    def test_custom_service_and_port_alias_are_respected(self):
        self.binding(9000, 'analytics', host='custom-analytics')
        envs = self.inject('clickhouse', [{'name': 'clickhouse', 'port': 9000, 'protocol': 'tcp'}])
        self.assertEqual(envs['CLICKHOUSE_ENDPOINT'], 'custom-analytics:9000')
        self.assertNotIn('ANALYTICS_HOST', envs)

    def test_service_mesh_loopback_binding_is_preserved(self):
        self.binding(9000, 'clickhouse', host='127.0.0.1')
        envs = self.inject('clickhouse', [{'name': 'clickhouse', 'port': 9000, 'protocol': 'tcp'}])
        self.assertEqual(envs['CLICKHOUSE_ENDPOINT'], '127.0.0.1:9000')

    def test_closed_internal_port_does_not_publish_an_endpoint(self):
        self.binding(9000, 'clickhouse', enabled=False)
        envs = self.inject('clickhouse', [{'name': 'clickhouse', 'port': 9000, 'protocol': 'tcp'}])
        self.assertNotIn('CLICKHOUSE_ENDPOINT', envs)

    def test_secondary_client_port_uses_its_own_platform_binding(self):
        self.binding(9000, 'clickhouse')
        self.binding(8123, 'clickhouse_http', host='grrestored-http')
        envs = self.inject('clickhouse', [{
            'name': 'clickhouse',
            'port': 9000,
            'protocol': 'tcp'
        }, {
            'name': 'clickhouse-http',
            'port': 8123,
            'protocol': 'http'
        }])
        self.assertEqual(envs['CLICKHOUSE_ENDPOINT'], 'grrestored:9000')
        self.assertEqual(envs['CLICKHOUSE_HTTP_ENDPOINT'], 'http://grrestored-http:8123')

    def test_empty_managed_host_is_not_replaced_by_native_service_dns(self):
        self.binding(9000, 'clickhouse', host='')
        with self.assertRaises(ServiceHandleException):
            self.inject('clickhouse', [{'name': 'clickhouse', 'port': 9000, 'protocol': 'tcp'}])
        self.adapter.env_service.add_service_env_var.assert_not_called()

    def test_invalid_managed_ports_fail_without_native_dns_fallback(self):
        self.binding(9000, 'clickhouse')
        for number in [None, True, 1.5, 'invalid', '0', '65536']:
            with self.subTest(number=number):
                self.adapter.port_service.get_port_variables.side_effect = None
                self.adapter.port_service.get_port_variables.return_value = {
                    'environment': [{
                        'name': 'CLICKHOUSE_HOST',
                        'value': 'grrestored'
                    }, {
                        'name': 'CLICKHOUSE_PORT',
                        'value': number
                    }]
                }
                with self.assertRaises(ServiceHandleException):
                    self.inject('clickhouse', [{'name': 'clickhouse', 'port': 9000, 'protocol': 'tcp'}])
                self.adapter.env_service.add_service_env_var.assert_not_called()

    def test_missing_alias_fails_as_pending_connection_information(self):
        self.binding(9000, '', host='grrestored')
        self.adapter.port_service.get_port_variables.side_effect = None
        self.adapter.port_service.get_port_variables.return_value = {'environment': []}
        with self.assertRaises(ServiceHandleException):
            self.inject('clickhouse', [{'name': 'clickhouse', 'port': 9000, 'protocol': 'tcp'}])
        self.adapter.env_service.add_service_env_var.assert_not_called()
