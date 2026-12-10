"""Read compatibility for retained legacy records, with no recovery mutation API."""
import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.test_settings")

import django  # noqa: E402

django.setup()

from django.test import TestCase  # noqa: E402

from console.models.main import ServiceRecycleBin, ServiceRelationRecycleBin  # noqa: E402
from console.repositories.app import recycle_bin_repo, relation_recycle_bin_repo  # noqa: E402
from www.models.main import TenantServiceInfo  # noqa: E402


# capability_id: console.component.legacy-recycle-records
class LegacyRecycleRecordReadTests(TestCase):
    def test_existing_configuration_and_relation_records_remain_readable_and_unchanged(self):
        record = ServiceRecycleBin.objects.create(tenant_id='legacy-team',
                                                  service_id='legacy-component',
                                                  service_key='legacy',
                                                  service_alias='legacy',
                                                  service_region='region',
                                                  category='application',
                                                  version='old-version',
                                                  image='example.invalid/legacy:old',
                                                  recovery_metadata={
                                                      'version': 1,
                                                      'service': {
                                                          'service_id': 'legacy-component'
                                                      }
                                                  })
        relation = ServiceRelationRecycleBin.objects.create(tenant_id='legacy-team',
                                                            service_id=record.service_id,
                                                            dep_service_id='legacy-dependency',
                                                            dep_order=0)
        before = (list(ServiceRecycleBin.objects.values()), list(ServiceRelationRecycleBin.objects.values()))
        self.assertEqual(recycle_bin_repo.get_team_trash_services('legacy-team').get().ID, record.ID)
        self.assertEqual(relation_recycle_bin_repo.get_by_service_id(record.service_id).get().ID, relation.ID)
        self.assertEqual(relation_recycle_bin_repo.get_by_dep_service_id('legacy-dependency').get().ID, relation.ID)
        self.assertEqual((list(ServiceRecycleBin.objects.values()), list(ServiceRelationRecycleBin.objects.values())), before)

    def test_retained_fields_accept_existing_component_string_capacities(self):
        values = {
            name: 'x' * TenantServiceInfo._meta.get_field(name).max_length
            for name in ('version', 'setting', 'extend_method', 'git_url')
        }
        record = ServiceRecycleBin(**values)
        for name, value in values.items():
            with self.subTest(field=name):
                self.assertEqual(ServiceRecycleBin._meta.get_field(name).clean(value, record), value)
