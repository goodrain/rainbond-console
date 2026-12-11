"""Generate non-secret installation bindings from the target platform's metadata."""
import copy
from dataclasses import dataclass
import json
import os
import re

from console.services.alarm_sso import ALARM_PLUGIN_ID, _identifier

SSO_PROTOCOL_ANNOTATION = 'rainbond.io/alarm-host-sso-protocol'
BINDING_NAMES = ('RAINBOND_SSO_CONTEXT_URL', 'RAINBOND_SSO_ENTERPRISE_ID', 'RAINBOND_SSO_REGION_NAME',
                 'RAINBOND_SSO_REGION_APP_ID', 'RAINBOND_SSO_PROTOCOL', 'RAINBOND_SSO_ENABLED')


class AlarmSSOUnsupported(ValueError):
    pass


@dataclass(frozen=True)
class _ConsoleAuthority:
    namespace: str
    pod_name: str
    pod_uid: str


def requires_alarm_host_sso(template):
    return ((template.get('platform_plugin') or {}).get('plugin_id') == ALARM_PLUGIN_ID
            and (template.get('annotations') or {}).get(SSO_PROTOCOL_ANNOTATION) == '1')


def console_authority(inventory, pod_name, pod_uid):
    """Project metadata only; a remote Region must never inherit this Console's URL."""
    if not pod_name or not pod_uid or not isinstance(inventory, dict) or not isinstance(inventory.get('list'), list):
        raise AlarmSSOUnsupported('ALARM_SSO_CONSOLE_AUTHORITY_UNAVAILABLE')
    groups = [item for item in inventory['list'] if isinstance(item, dict) and item.get('name') == 'rbd-app-ui']
    if len(groups) != 1 or not isinstance(groups[0].get('pods'), list):
        raise AlarmSSOUnsupported('ALARM_SSO_CONSOLE_AUTHORITY_UNAVAILABLE')
    metadata = [pod.get('metadata') for pod in groups[0]['pods'] if isinstance(pod, dict)]
    candidates = [item for item in metadata if isinstance(item, dict) and item.get('name') == pod_name]
    if len(candidates) != 1:
        raise AlarmSSOUnsupported('ALARM_SSO_CONSOLE_AUTHORITY_UNAVAILABLE')
    selected = candidates[0]
    namespace = selected.get('namespace')
    if (selected.get('uid') != pod_uid or selected.get('deletionTimestamp')
            or (selected.get('labels') or {}).get('name') != 'rbd-app-ui' or not isinstance(namespace, str)
            or len(namespace) > 63 or re.fullmatch(r'[a-z0-9](?:[-a-z0-9]*[a-z0-9])?', namespace) is None):
        raise AlarmSSOUnsupported('ALARM_SSO_CONSOLE_AUTHORITY_UNAVAILABLE')
    return _ConsoleAuthority(namespace, pod_name, pod_uid)


def alarm_binding_environment(enterprise, region, region_app_id, authority):
    if (not all(_identifier(value) for value in (enterprise, region, region_app_id))
            or not isinstance(authority, _ConsoleAuthority)):
        raise AlarmSSOUnsupported('ALARM_SSO_CONSOLE_AUTHORITY_UNAVAILABLE')
    url = ('http://rbd-app-ui.{}.svc.cluster.local:7070/console/regions/{}/plugins/{}/session-context'.format(
        authority.namespace, region, ALARM_PLUGIN_ID))
    return dict(RAINBOND_SSO_ENABLED='true',
                RAINBOND_SSO_PROTOCOL='1',
                RAINBOND_SSO_CONTEXT_URL=url,
                RAINBOND_SSO_ENTERPRISE_ID=enterprise,
                RAINBOND_SSO_REGION_NAME=region,
                RAINBOND_SSO_REGION_APP_ID=region_app_id)


def expected_alarm_bindings(tenant, region, region_app_id):
    from www.apiclient.regionapi import RegionInvokeApi

    if region.enterprise_id != tenant.enterprise_id:
        raise AlarmSSOUnsupported('ALARM_SSO_CONSOLE_AUTHORITY_UNAVAILABLE')
    pod_name, pod_uid = os.environ.get('POD_NAME', ''), os.environ.get('POD_UID', '')
    if not pod_name or not pod_uid:
        raise AlarmSSOUnsupported('ALARM_SSO_CONSOLE_AUTHORITY_UNAVAILABLE')
    response, inventory = RegionInvokeApi().get_rainbond_components(region.region_name, timeout=5, connect_timeout=2, retries=0)
    status = response.get('status') if isinstance(response, dict) else getattr(response, 'status', response)
    if str(status) != '200':
        raise AlarmSSOUnsupported('ALARM_SSO_CONSOLE_AUTHORITY_UNAVAILABLE')
    authority = console_authority(inventory, pod_name, pod_uid)
    return alarm_binding_environment(tenant.enterprise_id, region.region_name, region_app_id, authority)


def _alarm_binding_rows(backend):
    from console.services.app_config import env_var_service
    selected = {}
    for row in env_var_service.get_env_var(backend) or []:
        name = row.attr_name
        if not str(name).startswith('RAINBOND_SSO_'):
            continue
        if name not in BINDING_NAMES or name in selected:
            raise AlarmSSOUnsupported('ALARM_SSO_BINDING_CONFLICT')
        selected[name] = row
    return selected


def _assert_no_sso_attribute_override(backend):
    from console.services.k8s_attribute import k8s_attribute_service
    records = list((k8s_attribute_service.get_by_component_ids_and_name(backend.service_id, 'env') or [])[:2])
    if not records:
        return
    if len(records) != 1:
        raise AlarmSSOUnsupported('ALARM_SSO_BINDING_CONFLICT')
    try:
        import yaml
        raw = records[0].attribute_value
        values = yaml.safe_load(raw) if isinstance(raw, str) else raw
        if (not isinstance(values, list) or not all(isinstance(item, dict) for item in values)
                or any(str(item.get('name', '')).startswith('RAINBOND_SSO_') for item in values)):
            raise ValueError()
    except Exception:
        raise AlarmSSOUnsupported('ALARM_SSO_BINDING_CONFLICT') from None


def alarm_bindings_match(tenant, backend, expected):
    try:
        rows = _alarm_binding_rows(backend)
        _assert_no_sso_attribute_override(backend)
    except AlarmSSOUnsupported:
        return False
    return all(name in rows and rows[name].attr_value == value for name, value in expected.items())


def configure_alarm_host_sso(tenant, region, backend, region_app_id):
    from console.services.app_config import env_var_service
    values = expected_alarm_bindings(tenant, region, region_app_id)
    rows = _alarm_binding_rows(backend)
    _assert_no_sso_attribute_override(backend)
    enabled = rows.get('RAINBOND_SSO_ENABLED')
    other_values = {name: value for name, value in values.items() if name != 'RAINBOND_SSO_ENABLED'}
    if enabled and enabled.attr_value == 'true':
        if alarm_bindings_match(tenant, backend, other_values):
            return
        raise AlarmSSOUnsupported('ALARM_SSO_BINDING_CONFLICT')
    for name in BINDING_NAMES:
        value = values[name]
        if name == 'RAINBOND_SSO_ENABLED' and not alarm_bindings_match(tenant, backend, other_values):
            raise ValueError('ALARM_SSO_CONFIGURATION_UNAVAILABLE')
        existing = _alarm_binding_rows(backend).get(name)
        if existing and existing.attr_value == value:
            continue
        if existing:
            code, _, _ = env_var_service.update_env_by_env_id(tenant, backend, str(existing.ID), name, value, 'plugin-install')
        else:
            code, _, _ = env_var_service.add_service_env_var(tenant=tenant,
                                                             service=backend,
                                                             container_port=0,
                                                             name=name,
                                                             attr_name=name,
                                                             attr_value=value,
                                                             is_change=True,
                                                             scope='inner',
                                                             user_name='plugin-install')
        if code != 200:
            raise ValueError('ALARM_SSO_CONFIGURATION_UNAVAILABLE')
    if not alarm_bindings_match(tenant, backend, values):
        raise ValueError('ALARM_SSO_CONFIGURATION_UNAVAILABLE')


def _component_sso_values(component):
    values = {}

    def collect(name, value):
        if str(name).startswith('RAINBOND_SSO_'):
            values.setdefault(name, []).append(value)

    for field in ('service_env_map_list', 'service_connect_info_map_list'):
        for item in component.get(field, []):
            collect(item.get('attr_name'), item.get('attr_value'))
    for attribute in component.get('component_k8s_attributes', []):
        if attribute.get('name') == 'env':
            import yaml
            try:
                raw = attribute.get('attribute_value')
                entries = yaml.safe_load(raw) if isinstance(raw, str) else raw
                if not isinstance(entries, list) or not all(isinstance(item, dict) for item in entries):
                    raise ValueError()
                for item in entries:
                    collect(item.get('name'), item.get('value'))
            except Exception:
                raise ValueError('ALARM_SSO_EXPORT_ENVIRONMENT_INVALID') from None
    return values


def _alarm_export_intent(template):
    values = [_component_sso_values(component) for component in template.get('apps', [])]
    intended = requires_alarm_host_sso(template) or any(
        item.get('RAINBOND_SSO_ENABLED') == ['true'] or item.get('RAINBOND_SSO_PROTOCOL') == ['1'] for item in values)
    return values, intended


def portable_alarm_template(template, expected=None, backend_service_id=None):
    result = copy.deepcopy(template)
    if (result.get('platform_plugin') or {}).get('plugin_id') != ALARM_PLUGIN_ID:
        return result
    source_values, intended = _alarm_export_intent(result)
    if intended and any(source_values):
        active = [(component, values) for component, values in zip(result.get('apps', []), source_values) if values]
        if (expected is None or len(expected) != 6 or len(active) != 1 or active[0][0].get('service_id') != backend_service_id
                or active[0][1] != {
                    name: [value]
                    for name, value in expected.items()
                }):
            raise ValueError('ALARM_SSO_EXPORT_BINDINGS_UNPROVEN')
        annotations = result.get('annotations')
        if annotations is None:
            annotations = {}
        if not isinstance(annotations, dict):
            raise ValueError('ALARM_SSO_EXPORT_ANNOTATIONS_INVALID')
        annotations[SSO_PROTOCOL_ANNOTATION] = '1'
        result['annotations'] = annotations
    for component in result.get('apps', []):
        for name in ('service_env_map_list', 'service_connect_info_map_list'):
            if name in component:
                component[name] = [
                    item for item in component[name] if not str(item.get('attr_name', '')).startswith('RAINBOND_SSO_')
                ]
        for attribute in component.get('component_k8s_attributes', []):
            if attribute.get('name') != 'env':
                continue
            import yaml
            raw = attribute.get('attribute_value')
            try:
                values = yaml.safe_load(raw) if isinstance(raw, str) else raw
            except Exception:
                raise ValueError('ALARM_SSO_EXPORT_ENVIRONMENT_INVALID') from None
            if not isinstance(values, list) or not all(isinstance(item, dict) for item in values):
                raise ValueError('ALARM_SSO_EXPORT_ENVIRONMENT_INVALID')
            attribute['attribute_value'] = json.dumps(
                [item for item in values if not str(item.get('name', '')).startswith('RAINBOND_SSO_')])
    return result


def portable_alarm_source_template(template, team, region_name, app_id):
    """Public export proof only; never prepare or change the private restore snapshot."""
    if (template.get('platform_plugin') or {}).get('plugin_id') != ALARM_PLUGIN_ID:
        return portable_alarm_template(template)
    _, intended = _alarm_export_intent(template)
    if not intended:
        return portable_alarm_template(template)
    from console.repositories.region_app import region_app_repo
    from console.services.alarm_sso import _owned_alarm_installation
    from console.services.alarm_sso_bootstrap import _registered_backend
    from types import SimpleNamespace
    mapping = region_app_repo.get_region_app(region_name, app_id)
    if mapping is None:
        raise AlarmSSOUnsupported('ALARM_SSO_EXPORT_BINDINGS_UNPROVEN')
    context = _owned_alarm_installation(SimpleNamespace(enterprise_id=team.enterprise_id), region_name, mapping.region_app_id)
    if (isinstance(app_id, bool) or not isinstance(app_id, (int, str))
            or not str(app_id).isdigit() or context.app.ID != int(app_id)
            or context.tenant.tenant_id != team.tenant_id):
        raise AlarmSSOUnsupported('ALARM_SSO_EXPORT_BINDINGS_UNPROVEN')
    backend = _registered_backend(context)
    if not any(component.get('service_id') == backend.service_id for component in template.get('apps', [])):
        raise AlarmSSOUnsupported('ALARM_SSO_EXPORT_BINDINGS_UNPROVEN')
    expected = expected_alarm_bindings(context.tenant, context.region, mapping.region_app_id)
    if not alarm_bindings_match(context.tenant, backend, expected):
        raise AlarmSSOUnsupported('ALARM_SSO_EXPORT_BINDINGS_UNPROVEN')
    return portable_alarm_template(template, expected, backend.service_id)
