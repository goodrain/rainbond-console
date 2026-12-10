"""Normal deletion has no hidden recycle mutation; legacy rows stay untouched."""
from types import SimpleNamespace
from unittest import mock

from console.tests import vm_manage_view_test  # noqa: F401
from django.db import transaction
from django.test import TestCase
from django.urls import Resolver404, resolve

from console.models.main import ServiceRecycleBin, ServiceRelationRecycleBin
from console.services.app_actions.app_manage import AppManageService
from www.models.main import TenantServiceInfo


# capability_id: console.component-delete.normal-without-recycle
class NormalComponentDeletionTests(TestCase):
    def setUp(self):
        self.tenant = SimpleNamespace(tenant_id='test-team', tenant_name='test', enterprise_id='test-enterprise')
        self.user = SimpleNamespace(nick_name='test-operator')
        self.service = TenantServiceInfo.objects.create(tenant_id=self.tenant.tenant_id,
                                                        service_id='delete-target',
                                                        service_alias='target',
                                                        service_cname='Target',
                                                        service_key='target',
                                                        service_region='region',
                                                        service_source='docker_run',
                                                        category='application',
                                                        create_status='complete',
                                                        version='v1',
                                                        image='example.invalid/target:v1')
        self.legacy = ServiceRecycleBin.objects.create(tenant_id=self.tenant.tenant_id,
                                                       service_id='legacy-record',
                                                       service_alias='legacy',
                                                       service_cname='Retained legacy record',
                                                       service_key='legacy',
                                                       service_region='region',
                                                       category='application',
                                                       version='v0',
                                                       image='example.invalid/legacy:v0',
                                                       recovery_metadata={
                                                           'version': 1,
                                                           'legacy_marker': 'keep'
                                                       })
        ServiceRelationRecycleBin.objects.create(tenant_id=self.tenant.tenant_id,
                                                 service_id=self.legacy.service_id,
                                                 dep_service_id='legacy-dependency',
                                                 dep_order=0)
        self.manager = AppManageService()

    def legacy_rows(self):
        return (list(
            ServiceRecycleBin.objects.values().order_by('ID')), list(ServiceRelationRecycleBin.objects.values().order_by('ID')))

    def test_single_and_batch_delete_reuse_the_target_deletion_for_both_legacy_flags(self):
        before = self.legacy_rows()
        for method in ('delete', 'batch_delete'):
            for force in (False, True):
                service = TenantServiceInfo.objects.get(service_id=self.service.service_id)
                with self.subTest(method=method, force=force), transaction.atomic(), \
                        mock.patch.object(self.manager, '_AppManageService__is_service_running', return_value=False), \
                        mock.patch.object(self.manager, '_AppManageService__is_service_related', return_value=(False, '')), \
                        mock.patch.object(self.manager, '_AppManageService__is_service_mnt_related', return_value=(False, '')), \
                        mock.patch.object(self.manager, 'get_app_by_service', return_value=None), \
                        mock.patch.object(self.manager, 'truncate_service', return_value=(200, 'success')) as truncate:
                    self.assertEqual(getattr(self.manager, method)(self.user, self.tenant, service, force), (200, 'success'))
                    truncate.assert_called_once_with(self.tenant, service, self.user, None)
                self.assertEqual(self.legacy_rows(), before)

    def test_delete_again_does_not_move_a_component_or_dependencies_into_legacy_tables(self):
        before = self.legacy_rows()
        for force in (False, True):
            service = TenantServiceInfo.objects.get(service_id=self.service.service_id)
            with self.subTest(force=force), transaction.atomic(), \
                    mock.patch.object(self.manager, 'get_app_by_service', return_value=None), \
                    mock.patch.object(self.manager, 'really_delete_service') as delete:
                self.manager.delete_again(self.user, self.tenant, service, force)
                delete.assert_called_once_with(self.tenant, service, self.user, app=None)
            self.assertEqual(self.legacy_rows(), before)

    def test_running_or_referenced_components_still_refuse_deletion(self):
        for running, related, mounted, expected in ((True, False, False, 409), (False, True, False, 412), (False, False, True,
                                                                                                           412)):
            with self.subTest(running=running, related=related, mounted=mounted), \
                    mock.patch.object(self.manager, '_AppManageService__is_service_running', return_value=running), \
                    mock.patch.object(self.manager, '_AppManageService__is_service_related',
                                      return_value=(related, 'dependency')), \
                    mock.patch.object(self.manager, '_AppManageService__is_service_mnt_related',
                                      return_value=(mounted, 'consumer')), \
                    mock.patch.object(self.manager, 'truncate_service') as delete:
                code, _ = self.manager.delete(self.user, self.tenant, self.service, False)
                self.assertEqual(code, expected)
                delete.assert_not_called()


# capability_id: console.component-delete.removed-recycle-http
class RemovedRecycleEndpointTests(TestCase):
    def test_recycle_paths_are_not_public_endpoints(self):
        for path in ('/teams/team/recycle-bin', '/teams/team/recycle-bin/service/restore', '/teams/team/recycle-bin/service'):
            with self.subTest(path=path), self.assertRaises(Resolver404):
                resolve(path, urlconf='console.urls')

    def test_snapshot_and_snapshot_restore_routes_remain_available(self):
        for path in ('/teams/team/apps/service/vm-snapshots', '/teams/team/apps/service/vm-snapshots/snapshot/restore'):
            with self.subTest(path=path):
                self.assertIsNotNone(resolve(path, urlconf='console.urls').func)
