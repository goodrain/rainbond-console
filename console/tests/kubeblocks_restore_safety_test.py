from types import SimpleNamespace
from unittest import mock

from django.test import TestCase
from kubeblocks_cluster_validation_test import KubeBlocksService, kubeblocks_module
from console.models import KubeBlocksRestore
from console.services import kubeblocks_restore


class RestoreSafetyTests(TestCase):
    def setUp(self):
        KubeBlocksRestore.objects.all().delete()
        self.service = KubeBlocksService()
        self.old = SimpleNamespace(service_cname="db", service_id="old", tenant_id="team", k8s_component_name="db-clickhouse")
        self.new = mock.Mock(service_id="new", service_alias="restored", k8s_component_name="restored-clickhouse")
        self.user = mock.Mock(nick_name="operator")
        self.service.group_service.get_service_group_info = mock.Mock(return_value=SimpleNamespace(ID=1))
        for name in ("_add_to_application_group", "_create_region_service", "_configure_service_ports",
                     "_add_database_env_vars"):
            patch = mock.patch.object(self.service, name)
            patch.start()
            self.addCleanup(patch.stop)
        patches = [
            mock.patch.object(kubeblocks_module.app_service, "create_kubeblocks_component", return_value=(200, "", self.new)),
            mock.patch.object(self.service,
                              "restore_cluster_from_backup",
                              return_value=(200, {
                                  "bean": {
                                      "new_service": "restored-clickhouse"
                                  }
                              })),
            mock.patch.object(kubeblocks_module.region_api,
                              "get_kubeblocks_cluster_detail",
                              return_value=self.detail("running")),
            mock.patch.object(self.service, "_fetch_connection_info", return_value={"fresh": True}),
            mock.patch.object(self.service, "_deploy_component", return_value=(200, "", "event")),
            mock.patch.object(kubeblocks_restore.TenantServiceInfo.objects, "filter"),
            mock.patch.object(kubeblocks_restore.deploy_repo, "create_deploy_relation_by_service_id"),
            mock.patch.object(self.service, "delete_kubeblocks_cluster"),
        ]
        (self.create, self.submit, self.detail_api, self.connection, self.deploy, self.targets, self.relation, self.delete) = [
            p.start() for p in patches
        ]
        for patch in patches:
            self.addCleanup(patch.stop)
        self.targets.return_value.first.return_value = self.new

    @staticmethod
    def detail(phase):
        return {"status": 200}, {"bean": {"basic": {"name": "restored", "status": {"status": phase}}}}

    def restore(self):
        return self.service.restore_component_from_backup(None, self.user, "region", self.old, "backup")

    def test_accepted_restore_survives_transient_connection_failure_and_retries_once(self):
        for kind, component in (("mongodb", "mongodb"), ("elasticsearch", "mdit"), ("clickhouse", "clickhouse")):
            with self.subTest(engine=kind):
                KubeBlocksRestore.objects.all().delete()
                self.create.reset_mock()
                self.submit.reset_mock()
                self.deploy.reset_mock()
                self.old.k8s_component_name = "db-" + component
                self.connection.side_effect = TimeoutError()
                status, data = self.restore()
                self.assertEqual(status, 202)
                self.assertEqual(data["bean"]["restore_state"], "waiting_connection")
                self.delete.assert_not_called()
                self.new.delete.assert_not_called()
                self.connection.side_effect = None
                status, data = self.restore()
                self.assertEqual(status, 200)
                self.assertEqual(data["bean"]["restore_state"], "complete")
                self.assertEqual(self.restore()[0], 200)
                self.create.assert_called_once()
                self.submit.assert_called_once()
                self.deploy.assert_called_once()
                self.assertEqual(self.service._add_database_env_vars.call_args.kwargs["database_type"], kind)
                self.assertEqual(self.service._add_database_env_vars.call_args.kwargs["connect_ctx"], {"fresh": True})

    def test_waiting_ready_resumes_from_destination_detail_poll(self):
        self.detail_api.return_value = self.detail("creating")
        self.assertEqual(self.restore()[0], 202)
        self.connection.assert_not_called()
        self.detail_api.return_value = self.detail("running")
        result = kubeblocks_restore.reconcile_target(self.service, None, self.user, "region", self.new)
        self.assertEqual(result[0], 200)
        self.submit.assert_called_once()
        self.delete.assert_not_called()

    def test_explicit_terminal_failure_is_visible_and_retained(self):
        self.detail_api.return_value = self.detail("failed")
        status, data = self.restore()
        self.assertEqual(status, 409)
        self.assertEqual(data["bean"]["restore_state"], "failed")
        self.assertEqual(self.restore()[0], 409)
        self.submit.assert_called_once()
        self.delete.assert_not_called()

    def test_ambiguous_acceptance_does_not_resubmit_or_delete(self):
        self.submit.return_value = (503, {})
        self.detail_api.return_value = ({"status": 404}, {})
        self.assertEqual(self.restore()[0], 202)
        self.assertEqual(self.restore()[0], 202)
        self.submit.assert_called_once()
        self.delete.assert_not_called()
        self.new.delete.assert_not_called()
        self.detail_api.return_value = self.detail("running")
        self.assertEqual(self.restore()[0], 200)

    def test_preacceptance_rejection_removes_only_local_metadata(self):
        self.submit.return_value = (400, {})
        self.assertEqual(self.restore()[0], 409)
        self.new.delete.assert_called_once()
        self.delete.assert_not_called()
        self.assertEqual(self.restore()[0], 409)
        self.submit.assert_called_once()

    def test_failed_component_allocation_is_retryable_without_submitting(self):
        self.create.return_value = (500, "", None)
        self.assertEqual(self.restore()[0], 500)
        self.submit.assert_not_called()
        self.assertEqual(KubeBlocksRestore.objects.get().phase, "prepared")

    def test_partial_connection_sync_retries_without_recreating_region_or_restore(self):
        self.service._configure_service_ports.side_effect = TimeoutError()
        self.assertEqual(self.restore()[0], 202)
        self.service._configure_service_ports.side_effect = None
        self.assertEqual(self.restore()[0], 200)
        self.service._create_region_service.assert_called_once()
        self.submit.assert_called_once()
        self.deploy.assert_called_once()

    def test_legacy_engine_restores_use_fresh_credentials_and_existing_contract(self):
        for kind in ("mysql", "postgresql", "redis", "rabbitmq"):
            with self.subTest(engine=kind):
                KubeBlocksRestore.objects.all().delete()
                self.old.k8s_component_name = "db-" + kind
                self.assertEqual(self.restore()[0], 200)
                self.assertEqual(self.service._add_database_env_vars.call_args.kwargs["database_type"], kind)
                self.assertEqual(self.service._add_database_env_vars.call_args.kwargs["connect_ctx"], {"fresh": True})

    def test_restore_operation_must_succeed_even_if_cluster_is_running(self):
        self.detail_api.return_value = ({
            "status": 200
        }, {
            "bean": {
                "basic": {
                    "status": {
                        "status": "running"
                    }
                },
                "restore_phase": "Running"
            }
        })
        self.assertEqual(self.restore()[0], 202)
        self.connection.assert_not_called()
        self.detail_api.return_value = ({
            "status": 200
        }, {
            "bean": {
                "basic": {
                    "status": {
                        "status": "running"
                    }
                },
                "restore_phase": "Failed"
            }
        })
        status, data = self.restore()
        self.assertEqual(status, 409)
        self.assertEqual(data["bean"]["restore_state"], "failed")
        self.delete.assert_not_called()

    def test_retry_updates_existing_connection_values(self):
        service = KubeBlocksService()
        service.env_service = mock.Mock()
        stale = SimpleNamespace(ID=1, attr_value="stale")
        service.env_service.add_service_env_var.return_value = (412, "exists", stale)
        service.env_service.update_env_by_env_id.return_value = (200, "", stale)
        service._add_database_env_vars(None,
                                       self.user,
                                       "region",
                                       self.new,
                                       database_type="clickhouse",
                                       connect_ctx={"connect_infos": [{
                                           "user": "fresh-account",
                                           "password": "$DB_PASSWORD"
                                       }]})
        values = [call.args[4] for call in service.env_service.update_env_by_env_id.call_args_list]
        self.assertEqual(values, ["fresh-account", "$DB_PASSWORD"])

    def test_restore_table_is_registered_with_startup_schema_gate(self):
        from console.management.commands.verify_required_schema import REQUIRED_TABLES
        from django.db import connection
        self.assertIn(KubeBlocksRestore._meta.db_table, REQUIRED_TABLES)
        self.assertIn(KubeBlocksRestore._meta.db_table, connection.introspection.table_names())

    def test_deploy_rejection_stays_pending_without_claiming_success(self):
        self.deploy.return_value = (503, "", "")
        status, data = self.restore()
        self.assertEqual(status, 202)
        self.assertEqual(data["bean"]["restore_state"], "waiting_deploy")
        self.delete.assert_not_called()

    def test_restore_endpoint_returns_accepted_instead_of_success(self):
        from console.views.kubeblocks import KubeBlocksClusterRestoreView
        view = SimpleNamespace(tenant=None, user=self.user, response_region="region", service=self.old)
        with mock.patch.object(kubeblocks_module.kubeblocks_service,
                               "restore_component_from_backup",
                               return_value=(202, {
                                   "msg_show": "恢复处理中",
                                   "bean": {
                                       "restore_state": "waiting_connection"
                                   }
                               })):
            result = KubeBlocksClusterRestoreView.post(view, SimpleNamespace(data={"backup_name": "backup"}))
        self.assertEqual(result.status_code, 202)
        self.assertEqual(result.data["data"]["bean"]["restore_state"], "waiting_connection")

    def test_detail_poll_surfaces_pending_and_terminal_states(self):
        from console.views.kubeblocks import KubeBlocksClusterDetailView
        view = SimpleNamespace(tenant=None, user=self.user, response_region="region", service=self.new)
        for phase, expected in (("waiting_connection", "creating"), ("failed", "failed")):
            with self.subTest(phase=phase), \
                    mock.patch.object(kubeblocks_restore, "reconcile_target", return_value=(
                        409 if phase == "failed" else 202, {"msg_show": phase, "bean": {"restore_state": phase}})), \
                    mock.patch.object(kubeblocks_module.kubeblocks_service, "get_cluster_detail", return_value=(
                        200, {"bean": {"basic": {"status": {"status": "running"}}}})):
                result = KubeBlocksClusterDetailView.get(view, SimpleNamespace(query_params={}))
            self.assertEqual(result.data["data"]["bean"]["basic"]["status"]["status"], expected)
            self.assertEqual(result.data["data"]["bean"]["restore"]["restore_state"], phase)
