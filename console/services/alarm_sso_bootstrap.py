"""Prepare/read back only the registered alarm source; no registry or runtime changes."""
from urllib.parse import urlsplit

from console.services.alarm_sso import (
    ALARM_PLUGIN_ID,
    AlarmSessionError,
    _identifier,
    _owned_alarm_installation,
    _require_alarm_admin,
)
from console.services.alarm_sso_installation import (
    AlarmSSOUnsupported,
    alarm_bindings_match,
    configure_alarm_host_sso,
    expected_alarm_bindings,
)


def _registered_backend(context):
    from www.models.main import ServiceGroupRelation, TenantServiceInfo, TenantServicesPort
    raw = context.registration.get('backend_service')
    if not isinstance(raw, str) or not raw:
        raise AlarmSessionError(403, 'ALARM_SOURCE_OWNER_MISMATCH')
    try:
        address = urlsplit(raw if '://' in raw else 'http://' + raw)
        suffixes = ('.' + context.tenant.namespace + '.svc.cluster.local', '.' + context.tenant.namespace + '.svc')
        hostname = address.hostname or ''
        suffix = next((item for item in suffixes if hostname.endswith(item)), None)
        service_name = hostname[:-len(suffix)] if suffix else ''
        if (address.scheme not in ('http', 'https') or address.username is not None or address.password is not None
                or address.query or address.fragment or address.path not in ('', '/') or not _identifier(service_name)
                or not address.port):
            raise ValueError()
    except ValueError:
        raise AlarmSessionError(403, 'ALARM_SOURCE_OWNER_MISMATCH') from None
    ports = list(
        TenantServicesPort.objects.filter(tenant_id=context.tenant.tenant_id,
                                          k8s_service_name=service_name,
                                          container_port=address.port)[:2])
    if len(ports) != 1:
        raise AlarmSessionError(403, 'ALARM_SOURCE_OWNER_MISMATCH')
    backend = TenantServiceInfo.objects.filter(tenant_id=context.tenant.tenant_id,
                                               service_region=context.region.region_name,
                                               service_id=ports[0].service_id).first()
    if backend is None or not _identifier(backend.service_id) or not ServiceGroupRelation.objects.filter(
            tenant_id=context.tenant.tenant_id,
            region_name=context.region.region_name,
            group_id=context.app.ID,
            service_id=backend.service_id).exists():
        raise AlarmSessionError(403, 'ALARM_SOURCE_OWNER_MISMATCH')
    return backend


def alarm_source_bootstrap(user, arguments, prepare=False):
    """Bounded user-admin MCP operation. Its readback never mutates the source."""
    if (not isinstance(arguments, dict) or set(arguments) != {'team_name', 'region_name', 'app_id'}
            or not _identifier(arguments.get('team_name')) or not _identifier(arguments.get('region_name'))
            or type(arguments.get('app_id')) is not int or not 0 < arguments['app_id'] <= 2147483647):
        raise AlarmSessionError(400, 'INVALID_ALARM_SOURCE_CONTEXT')
    if getattr(user, 'agent_group_mcp_context', None) is not None:
        raise AlarmSessionError(403, 'ALARM_SOURCE_DELEGATION_FORBIDDEN')
    if getattr(user, 'alarm_source_session_only', False):
        raise AlarmSessionError(401, 'ALARM_SOURCE_FRESH_AUTHENTICATION_REQUIRED')
    try:
        from console.repositories.region_app import region_app_repo
        current = _require_alarm_admin(user)
        mapping = region_app_repo.get_region_app(arguments['region_name'], arguments['app_id'])
        if mapping is None or not _identifier(mapping.region_app_id):
            raise AlarmSessionError(403, 'ALARM_SOURCE_OWNER_MISMATCH')
        context = _owned_alarm_installation(current, arguments['region_name'], mapping.region_app_id)
        if context.app.ID != arguments['app_id'] or context.tenant.tenant_name != arguments['team_name']:
            raise AlarmSessionError(403, 'ALARM_SOURCE_OWNER_MISMATCH')
        backend = _registered_backend(context)
        expected = expected_alarm_bindings(context.tenant, context.region, mapping.region_app_id)
        if prepare:
            configure_alarm_host_sso(context.tenant, context.region, backend, mapping.region_app_id)
        matches = alarm_bindings_match(context.tenant, backend, expected)
        return dict(protocol=1,
                    phase='prepared' if matches else 'unprepared',
                    binding_matches=matches,
                    enterprise_id=current.enterprise_id,
                    team_name=context.tenant.tenant_name,
                    region_name=context.region.region_name,
                    plugin_id=ALARM_PLUGIN_ID,
                    app_id=context.app.ID,
                    region_app_id=mapping.region_app_id,
                    backend_service_id=backend.service_id)
    except AlarmSessionError:
        raise
    except AlarmSSOUnsupported:
        raise AlarmSessionError(409, 'ALARM_SOURCE_PREPARATION_UNSUPPORTED') from None
    except Exception:
        raise AlarmSessionError(503, 'ALARM_SOURCE_PREPARATION_UNAVAILABLE') from None
