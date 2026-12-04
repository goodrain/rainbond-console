FROM registry.cn-hangzhou.aliyuncs.com/goodrain/rainbond:v6.11.0-dev-port-layout-20261204-1156@sha256:c6a9cdd6b837e155fac45cf2af159a3e10c7b032e34271e3eb4271159382fdd9
COPY console/services/cleanup_*.py /app/ui/console/services/
COPY console/views/cleanup_*.py /app/ui/console/views/
COPY console/urls/cleanup_inventory.py /app/ui/console/urls/cleanup_inventory.py
COPY www/apiclient/regionapi.py /tmp/cleanup-regionapi-source.py
COPY scripts/patch_cleanup_region_methods.py /tmp/patch_cleanup_region_methods.py
COPY console/services/rbd_plugin_sync_service.py /tmp/cleanup-rbd-sync-source.py
COPY scripts/cleanup_rbd_sync_baseline.py /tmp/cleanup-rbd-sync-baseline.py
COPY console/views/rbd_plugin.py /tmp/cleanup-plugin-view-source.py
COPY scripts/cleanup_plugin_view_baseline.py /tmp/cleanup-plugin-view-baseline.py
RUN python /tmp/patch_cleanup_region_methods.py && python -m py_compile /app/ui/www/apiclient/regionapi.py
COPY console/tests/cleanup_system_identity_verification_test.py console/tests/cleanup_managed_installation_test.py console/tests/cleanup_core_bridge_test.py console/tests/cleanup_installation_test.py console/tests/cleanup_inventory_test.py console/tests/rbd_plugin_sync_service_test.py console/tests/cleanup_gateway_test.py /app/ui/console/tests/
RUN cd /app/ui && PYTHONPATH=. python -m unittest console.tests.cleanup_system_identity_verification_test console.tests.cleanup_managed_installation_test console.tests.cleanup_core_bridge_test console.tests.cleanup_installation_test console.tests.cleanup_inventory_test console.tests.rbd_plugin_sync_service_test console.tests.cleanup_gateway_test
LABEL io.rainbond.cleanup.source="42e9b9482752d2836848b4effa898d598032c719"
