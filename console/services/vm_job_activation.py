"""Start VM jobs only for an installed, enabled platform plugin."""
import logging
import os
import threading
import time


logger = logging.getLogger('default')
VM_PLUGIN_NAMES = {'rainbond-vm', 'rainbond-vm-amd64', 'rainbond-vm-arm64'}


def vm_plugin_installed():
    # This reads the generic plugin registry, never VM/KubeVirt health or jobs.
    # Import Django lazily so optional plugin discovery cannot delay web startup.
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'goodrain_web.settings')
    import django
    django.setup()
    from django.db import close_old_connections, connections
    from console.models.main import RegionConfig
    from www.apiclient.regionapi import RegionInvokeApi

    close_old_connections()
    try:
        client = RegionInvokeApi()
        uncertain = False
        for region in RegionConfig.objects.filter(status='1'):
            try:
                response, body = client.list_plugins(region.enterprise_id, region.region_name, False,
                                                     connect_timeout=2, timeout=3, retries=0)
            except Exception:
                uncertain = True
                logger.warning('vm_job_plugin_registry_unavailable')
                continue
            plugins = body.get('list') if isinstance(body, dict) else None
            if not isinstance(response, dict) or response.get('status') != 200 or not isinstance(plugins, list):
                uncertain = True
                continue
            for plugin in plugins:
                if (isinstance(plugin, dict) and str(plugin.get('name', '')).lower() in VM_PLUGIN_NAMES
                        and str(plugin.get('enable_status', 'true')).strip().lower() != 'false'):
                    return True
        return None if uncertain else False
    finally:
        connections.close_all()


class VMJobActivation:
    """Refresh installation metadata without blocking web supervision or shutdown."""

    def __init__(self, check=None, interval=30):
        self.check = check or vm_plugin_installed
        self.interval = interval
        self.enabled = False
        self.checking = False
        self.next_check = 0

    def __call__(self):
        if not self.checking and time.monotonic() >= self.next_check:
            self.checking = True
            try:
                threading.Thread(target=self.refresh, name='platform-plugin-registry', daemon=True).start()
            except RuntimeError:
                self.next_check = time.monotonic() + self.interval
                self.checking = False
                logger.warning('vm_job_plugin_registry_unavailable')
        return self.enabled

    def refresh(self):
        try:
            result = self.check()
            if result is True:
                self.enabled = True
            elif result is False:
                self.enabled = False
            else:
                logger.warning('vm_job_plugin_registry_unavailable')
        except Exception:
            logger.warning('vm_job_plugin_registry_unavailable')
        finally:
            self.next_check = time.monotonic() + self.interval
            self.checking = False
