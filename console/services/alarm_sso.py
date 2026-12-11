"""Online authorization for one registered alarm installation; never issues credentials."""
import re
from types import SimpleNamespace

ALARM_PLUGIN_ID = 'rainbond-enterprise-alarm'
_SCOPE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z')


class AlarmSessionError(Exception):
    def __init__(self, status, code):
        self.status = status
        self.code = code
        super().__init__(code)


def _identifier(value):
    return isinstance(value, str) and _SCOPE.fullmatch(value) is not None


def _require_alarm_admin(user):
    user_id = getattr(user, 'user_id', None)
    if type(user_id) is not int or user_id <= 0:
        raise AlarmSessionError(401, 'ALARM_SESSION_EXPIRED')
    from console.repositories.enterprise_repo import enterprise_user_perm_repo
    from www.models.main import Users
    current = Users.objects.filter(user_id=user_id).first()
    if current is None or not current.is_active:
        raise AlarmSessionError(401, 'ALARM_SESSION_EXPIRED')
    if not current.enterprise_id or not enterprise_user_perm_repo.is_admin(current.enterprise_id, user_id):
        raise AlarmSessionError(403, 'ALARM_SESSION_FORBIDDEN')
    return current


def _owned_alarm_installation(current, region_name, region_app_id):
    from console.repositories.region_app import region_app_repo
    from console.repositories.region_repo import region_repo
    from www.apiclient.regionapi import RegionInvokeApi
    from www.models.main import ServiceGroup, Tenants
    enterprise = current.enterprise_id
    region = region_repo.get_enterprise_region_by_region_name(enterprise, region_name)
    if region is None or region.enterprise_id != enterprise:
        raise AlarmSessionError(403, 'ALARM_SESSION_FORBIDDEN')
    response, payload = RegionInvokeApi().list_plugins(enterprise, region_name, False, timeout=5, connect_timeout=2, retries=0)
    status = response.get('status') if isinstance(response, dict) else getattr(response, 'status', response)
    if str(status) != '200' or not isinstance(payload, dict) or not isinstance(payload.get('list'), list):
        raise AlarmSessionError(503, 'ALARM_SESSION_UNAVAILABLE')
    if not all(isinstance(item, dict) for item in payload['list']):
        raise AlarmSessionError(503, 'ALARM_SESSION_UNAVAILABLE')
    registrations = [item for item in payload['list'] if item.get('name') == ALARM_PLUGIN_ID]
    if not registrations:
        raise AlarmSessionError(404, 'ALARM_INSTALLATION_NOT_FOUND')
    if len(registrations) != 1:
        raise AlarmSessionError(503, 'ALARM_SESSION_UNAVAILABLE')
    registration = registrations[0]
    if registration.get('region_app_id') != region_app_id:
        raise AlarmSessionError(403, 'ALARM_SESSION_FORBIDDEN')
    tenant = Tenants.objects.filter(tenant_name=registration.get('team_name'), enterprise_id=enterprise).first()
    if (tenant is None or tenant.enterprise_id != enterprise or tenant.tenant_name != registration.get('team_name')
            or not tenant.namespace or tenant.namespace != registration.get('namespace')):
        raise AlarmSessionError(403, 'ALARM_SESSION_FORBIDDEN')
    app_id = region_app_repo.get_app_id(region_name, region_app_id)
    app = ServiceGroup.objects.filter(ID=app_id, tenant_id=tenant.tenant_id, region_name=region_name).first()
    if app is None:
        raise AlarmSessionError(403, 'ALARM_SESSION_FORBIDDEN')
    return SimpleNamespace(user=current, tenant=tenant, region=region, app=app, registration=registration)


def alarm_session_context(user, region_name, body):
    """Recheck user, role, enterprise/region and the actual plugin owner each time."""
    if (not _identifier(region_name) or not isinstance(body, dict) or set(body) != {'region_app_id'}
            or not _identifier(body['region_app_id'])):
        raise AlarmSessionError(400, 'INVALID_ALARM_SESSION_CONTEXT')
    try:
        current = _require_alarm_admin(user)
        _owned_alarm_installation(current, region_name, body['region_app_id'])
        if not isinstance(current.nick_name, str) or not current.nick_name:
            raise AlarmSessionError(401, 'ALARM_SESSION_EXPIRED')
        return dict(protocol=1,
                    user_id=current.user_id,
                    username=current.nick_name,
                    enterprise_id=current.enterprise_id,
                    region_name=region_name,
                    plugin_id=ALARM_PLUGIN_ID,
                    region_app_id=body['region_app_id'],
                    access=True,
                    role='Admin')
    except AlarmSessionError:
        raise
    except Exception:
        raise AlarmSessionError(503, 'ALARM_SESSION_UNAVAILABLE') from None
