"""Normal administrator MCP tools for the existing registered alarm source."""
from console.services.alarm_sso import AlarmSessionError, _require_alarm_admin
from console.services.alarm_sso_bootstrap import alarm_source_bootstrap


class MCPAlarmSSOTools:
    PREPARE = 'rainbond_prepare_alarm_host_sso'
    STATUS = 'rainbond_get_alarm_host_sso_status'

    def handles(self, name):
        return name in (self.PREPARE, self.STATUS)

    def list_tools(self, user=None):
        if (getattr(user, 'agent_group_mcp_context', None) is not None or getattr(user, 'alarm_source_session_only', False)):
            return []
        explicit = getattr(user, 'is_enterprise_admin', None)
        if explicit is not None:
            if not explicit:
                return []
        else:
            try:
                _require_alarm_admin(user)
            except Exception:
                return []
        schema = {
            'type': 'object',
            'additionalProperties': False,
            'properties': {
                'team_name': {
                    'type': 'string',
                    'minLength': 1,
                    'maxLength': 64
                },
                'region_name': {
                    'type': 'string',
                    'minLength': 1,
                    'maxLength': 64
                },
                'app_id': {
                    'type': 'integer',
                    'minimum': 1,
                    'maximum': 2147483647
                }
            },
            'required': ['team_name', 'region_name', 'app_id']
        }
        return [{
            'name': 'rainbond_prepare_alarm_host_sso',
            'inputSchema': schema,
            'description': 'Prepare only the registered alarm source bindings. On unknown outcome use status; do not replay.',
            'annotations': {
                'readOnlyHint': False,
                'destructiveHint': False,
                'idempotentHint': True
            }
        }, {
            'name': 'rainbond_get_alarm_host_sso_status',
            'inputSchema': schema,
            'description': 'Read current registered alarm source binding status without returning binding values.',
            'annotations': {
                'readOnlyHint': True,
                'destructiveHint': False,
                'idempotentHint': True
            }
        }]

    def call_tool(self, user, name, arguments):
        try:
            if not self.handles(name):
                raise AlarmSessionError(404, 'ALARM_SOURCE_TOOL_NOT_FOUND')
            return alarm_source_bootstrap(user, arguments, prepare=name == self.PREPARE)
        except AlarmSessionError as exc:
            from console.exception.main import ServiceHandleException
            raise ServiceHandleException(msg=exc.code, msg_show='告警源免登录配置未就绪或无访问权限', status_code=exc.status) from None


mcp_alarm_sso_tools = MCPAlarmSSOTools()
