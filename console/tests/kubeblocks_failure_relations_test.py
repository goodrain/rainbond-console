"""Failed allocations must not leave application membership behind."""
from types import SimpleNamespace
from unittest import mock

from django.test import TestCase
from kubeblocks_cluster_validation_test import KubeBlocksService, kubeblocks_module
import kubeblocks_restore_safety_test as restore_tests
from console.models import KubeBlocksRestore
from www.models.main import ServiceGroupRelation, TenantServiceInfo


class FailedDatabaseRelationsTests(TestCase):
    def setUp(self):
        self.adapter = KubeBlocksService()
        self.adapter.delete_kubeblocks_cluster = mock.Mock()
        self.tenant = SimpleNamespace(tenant_id='team', tenant_name='team')
        self.component = TenantServiceInfo.objects.create(service_id='a' * 32,
                                                          tenant_id='team',
                                                          service_key='a' * 32,
                                                          service_alias='gr000001',
                                                          service_region='region',
                                                          service_cname='failed database')
        self.relation = ServiceGroupRelation.objects.create(service_id=self.component.service_id,
                                                            tenant_id='team',
                                                            group_id=106,
                                                            region_name='region')

    def test_failed_creation_removes_metadata_and_application_relation(self):
        self.adapter._cleanup_on_failure(self.component, self.tenant, 'region')
        self.assertFalse(TenantServiceInfo.objects.filter(service_id='a' * 32).exists())
        self.assertFalse(ServiceGroupRelation.objects.filter(pk=self.relation.pk).exists())
        self.adapter.delete_kubeblocks_cluster.assert_called_once_with(['a' * 32], 'region', strict=True)

    def test_other_component_memberships_are_preserved(self):
        other = ServiceGroupRelation.objects.create(service_id='b' * 32, tenant_id='team', group_id=107, region_name='region')
        self.adapter._cleanup_on_failure(self.component, self.tenant, 'region')
        self.assertFalse(ServiceGroupRelation.objects.filter(pk=self.relation.pk).exists())
        self.assertTrue(ServiceGroupRelation.objects.filter(pk=other.pk).exists())

    def test_metadata_failure_rolls_back_membership_cleanup(self):
        with mock.patch.object(self.component, 'delete', side_effect=RuntimeError('metadata delete failed')):
            self.adapter._cleanup_on_failure(self.component, self.tenant, 'region')
        self.assertTrue(TenantServiceInfo.objects.filter(service_id='a' * 32).exists())
        self.assertTrue(ServiceGroupRelation.objects.filter(pk=self.relation.pk).exists())

    def test_membership_failure_preserves_component_metadata(self):
        self.adapter.group_service = mock.Mock()
        self.adapter.group_service.delete_service_group_relation_by_service_id.side_effect = RuntimeError(
            'membership cleanup failed')
        self.adapter._cleanup_on_failure(self.component, self.tenant, 'region')
        self.assertTrue(TenantServiceInfo.objects.filter(service_id='a' * 32).exists())
        self.assertTrue(ServiceGroupRelation.objects.filter(pk=self.relation.pk).exists())

    def test_cluster_cleanup_exception_preserves_local_records(self):
        self.adapter.delete_kubeblocks_cluster.side_effect = TimeoutError()
        self.adapter._cleanup_on_failure(self.component, self.tenant, 'region')
        self.assertTrue(TenantServiceInfo.objects.filter(service_id='a' * 32).exists())
        self.assertTrue(ServiceGroupRelation.objects.filter(pk=self.relation.pk).exists())

    def test_cluster_api_failure_keeps_local_ownership_records(self):
        self.adapter.delete_kubeblocks_cluster = KubeBlocksService.delete_kubeblocks_cluster.__get__(self.adapter)
        with mock.patch.object(kubeblocks_module.region_api, 'delete_kubeblocks_cluster', return_value=({'status': 503}, {})):
            self.adapter._cleanup_on_failure(self.component, self.tenant, 'region')
        self.assertTrue(TenantServiceInfo.objects.filter(service_id='a' * 32).exists())
        self.assertTrue(ServiceGroupRelation.objects.filter(pk=self.relation.pk).exists())

    def test_cluster_api_transport_failure_keeps_local_ownership_records(self):
        self.adapter.delete_kubeblocks_cluster = KubeBlocksService.delete_kubeblocks_cluster.__get__(self.adapter)
        with mock.patch.object(kubeblocks_module.region_api, 'delete_kubeblocks_cluster', side_effect=TimeoutError()):
            self.adapter._cleanup_on_failure(self.component, self.tenant, 'region')
        self.assertTrue(TenantServiceInfo.objects.filter(service_id='a' * 32).exists())
        self.assertTrue(ServiceGroupRelation.objects.filter(pk=self.relation.pk).exists())


class RejectedRestoreRelationsTests(TestCase):
    def setUp(self):
        self.fixture = restore_tests.RestoreSafetyTests('test_preacceptance_rejection_removes_only_local_metadata')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.submit.return_value = (400, {})
        self.relation = ServiceGroupRelation.objects.create(service_id='new',
                                                            tenant_id='team',
                                                            group_id=106,
                                                            region_name='region')

    def test_rejected_restore_removes_only_local_component_and_membership(self):
        status, _ = self.fixture.restore()
        self.assertEqual(status, 409)
        self.fixture.new.delete.assert_called_once()
        self.assertFalse(ServiceGroupRelation.objects.filter(pk=self.relation.pk).exists())
        self.fixture.delete.assert_not_called()
        self.assertEqual(KubeBlocksRestore.objects.get().phase, 'rejected')

    def test_rejected_metadata_failure_keeps_membership_for_inspection(self):
        self.fixture.new.delete.side_effect = RuntimeError('metadata delete failed')
        with self.assertRaises(RuntimeError):
            self.fixture.restore()
        self.assertTrue(ServiceGroupRelation.objects.filter(pk=self.relation.pk).exists())
        self.fixture.delete.assert_not_called()
