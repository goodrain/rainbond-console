# -*- coding: utf8 -*-
import codecs
import json
import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, unquote, urlencode

import httplib2
import urllib3
from addict import Dict as AttributeDict
from django.http import StreamingHttpResponse

from console.exception.main import ServiceHandleException
from console.models.main import RegionConfig, ConsoleSysConfig
from django import http
from django.conf import settings

from console.repositories.app import service_repo
from console.repositories.app_config import configuration_repo, domain_repo
from www.apiclient.baseclient import client_auth_service
from www.apiclient.exception import err_region_not_found
from www.apiclient.region_types import AppStatus, PodDetail, TenantServices
from www.apiclient.regionapibaseclient import RegionApiBaseHttpClient, Configuration
from www.models.main import TenantRegionInfo, Tenants, ServiceGroup
from www.utils.return_message import get_exception_message
from console.exception.bcode import ErrNamespaceExists
from console.repositories.k8s_resources import k8s_resources_repo
from console.repositories.region_app import region_app_repo

logger = logging.getLogger('default')


class RegionInvokeApi(RegionApiBaseHttpClient):
    PLUGIN_BACKEND_METHODS = frozenset(("GET", "POST", "PUT", "DELETE"))
    PLUGIN_BACKEND_HEADERS = {
        "x-ai-team-name": "X-AI-Team-Name",
        "x-ai-region-name": "X-AI-Region-Name",
        "x-ai-team-namespace": "X-AI-Team-Namespace",
        "x-ai-actor-id": "X-AI-Actor-ID",
        "x-ai-can-read-secrets": "X-AI-Can-Read-Secrets",
    }
    PLUGIN_NAME_PATTERN = re.compile(r"^[a-z0-9](?:[-a-z0-9]*[a-z0-9])?$")

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        RegionApiBaseHttpClient.__init__(self, *args, **kwargs)
        self.default_headers: Dict[str, Any] = {'Connection': 'keep-alive', 'Content-Type': 'application/json'}

    def cleanup_proxy_request(self, enterprise_id: str, region_name: str, path: str,
                              body: bytes) -> Tuple[int, Dict[str, Any]]:
        """Forward only fixed cleanup paths with server-owned credentials and verified TLS."""
        from console.services.cleanup_core_bridge import allowed_core_path
        if not allowed_core_path(path) or len(body) > 16384:
            raise ServiceHandleException("invalid cleanup coordination request", status_code=400)
        return self._cleanup_control_request(enterprise_id, region_name, path, body)

    def cleanup_upload_inventory(self, enterprise_id: str, region_name: str,
                                 event_ids: list[str]) -> Tuple[int, Dict[str, Any]]:
        """Read chunks for server-selected owned events; not exposed by the generic plugin bridge."""
        if (not isinstance(event_ids, list) or not 1 <= len(event_ids) <= 50
                or any(not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', value)
                       for value in event_ids) or len(set(event_ids)) != len(event_ids)):
            raise ValueError('invalid upload event scope')
        body = json.dumps({'event_ids': event_ids}).encode('utf-8')
        return self._cleanup_control_request(enterprise_id, region_name, '/v2/cleanup/uploads/inventory', body)

    def delete_cleanup_upload_chunks(self, enterprise_id: str, region_name: str,
                                     command: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
        """Delete one server-owned upload session through the fixed internal path."""
        required = {'operation_id', 'session_id', 'event_id', 'state_fingerprint', 'storage_fingerprint', 'idle_days'}
        if not isinstance(command, dict) or set(command) != required:
            raise ValueError('invalid upload deletion command')
        if not isinstance(command['operation_id'], str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', command['operation_id']):
            raise ValueError('invalid upload deletion operation')
        for field in ('session_id', 'event_id'):
            if not isinstance(command[field], str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', command[field]):
                raise ValueError('invalid upload deletion identity')
        for field in ('state_fingerprint', 'storage_fingerprint'):
            if not isinstance(command[field], str) or not re.fullmatch(r'[a-f0-9]{64}', command[field]):
                raise ValueError('invalid upload deletion fingerprint')
        if type(command['idle_days']) is not int or not 1 <= command['idle_days'] <= 365:
            raise ValueError('invalid upload deletion rule')
        body = json.dumps(command).encode('utf-8')
        return self._cleanup_control_request(enterprise_id, region_name, '/v2/cleanup/uploads/chunks/delete', body)

    def inspect_cleanup_upload_chunks(self, enterprise_id: str, region_name: str,
                                      command: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
        """Read one original upload deletion receipt through a fixed internal path."""
        required = {'operation_id', 'session_id', 'event_id', 'state_fingerprint', 'storage_fingerprint'}
        if not isinstance(command, dict) or set(command) != required:
            raise ValueError('invalid upload inspection command')
        if not isinstance(command['operation_id'], str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', command['operation_id']):
            raise ValueError('invalid upload inspection operation')
        for field in ('session_id', 'event_id'):
            if not isinstance(command[field], str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', command[field]):
                raise ValueError('invalid upload inspection identity')
        for field in ('state_fingerprint', 'storage_fingerprint'):
            if not isinstance(command[field], str) or not re.fullmatch(r'[a-f0-9]{64}', command[field]):
                raise ValueError('invalid upload inspection fingerprint')
        body = json.dumps(command).encode('utf-8')
        return self._cleanup_control_request(enterprise_id, region_name, '/v2/cleanup/uploads/chunks/inspect', body)

    def register_cleanup_console_writer(self, enterprise_id: str, region_name: str,
                                        pod: str, pod_uid: str) -> Tuple[int, Dict[str, Any]]:
        """Announce only this Console runtime; the plugin bridge cannot reach this path."""
        if (not re.fullmatch(r'[a-z0-9][a-z0-9.-]{0,252}', pod)
                or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}', pod_uid)):
            raise ValueError('invalid Console runtime identity')
        body = json.dumps({'pod': pod, 'pod_uid': pod_uid, 'protocol': 'registry-reference-v1'}).encode('utf-8')
        return self._cleanup_control_request(enterprise_id, region_name, '/v2/cleanup/reference-writers/console', body)

    def bootstrap_ai_engine_platform_token(self, enterprise_id: str, region_name: str) -> str:
        """Read/bootstrap the isolated credential over the authenticated Region channel."""
        try:
            if not self.get_enterprise_region_info(enterprise_id, region_name):
                raise ValueError()
            status, result = self._cleanup_control_request(enterprise_id,
                                                           region_name,
                                                           "/v2/platform/plugins/rainbond-ai-engine/platform-token",
                                                           b"{}",
                                                           ai_platform=True)
            value = (result.get("bean") or {}).get("token")
            if status != 200 or not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
                raise ValueError()
            return value
        except Exception:
            raise ServiceHandleException("AI Engine platform credential unavailable", status_code=503) from None

    def set_ai_engine_platform_env(self,
                                   enterprise_id: str,
                                   region_name: str,
                                   tenant_name: str,
                                   service_alias: str,
                                   value: str,
                                   create: bool = False) -> None:
        self._set_ai_engine_credential_env("AI_ENGINE_PLATFORM_TOKEN",
                                           enterprise_id,
                                           region_name,
                                           tenant_name,
                                           service_alias,
                                           value,
                                           create=create)

    def set_ai_engine_monitoring_env(self,
                                     enterprise_id: str,
                                     region_name: str,
                                     tenant_name: str,
                                     service_alias: str,
                                     value: str,
                                     create: bool = False) -> None:
        self._set_ai_engine_credential_env("AI_ENGINE_MONITORING_TOKEN",
                                           enterprise_id,
                                           region_name,
                                           tenant_name,
                                           service_alias,
                                           value,
                                           create=create)

    def _set_ai_engine_credential_env(self,
                                      name: str,
                                      enterprise_id: str,
                                      region_name: str,
                                      tenant_name: str,
                                      service_alias: str,
                                      value: str,
                                      create: bool = False) -> None:
        """Only these two credentials may use the verified platform control channel."""
        try:
            valid_value = isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{64}", value))
            if name == "AI_ENGINE_MONITORING_TOKEN":
                valid_value = (isinstance(value, str) and 32 <= len(value) <= 4096
                               and all(33 <= ord(char) <= 126 for char in value))
            if (not self.get_enterprise_region_info(enterprise_id, region_name) or not isinstance(value, str)
                    or name not in ("AI_ENGINE_PLATFORM_TOKEN", "AI_ENGINE_MONITORING_TOKEN") or not valid_value
                    or not isinstance(create, bool)
                    or any(not isinstance(item, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", item)
                           for item in (tenant_name, service_alias))):
                raise ValueError()
            tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
            region_tenant_name = tenant_region.region_tenant_name
            if not isinstance(region_tenant_name, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}",
                                                                           region_tenant_name):
                raise ValueError()
            path = "/v2/tenants/{}/services/{}/env".format(region_tenant_name, service_alias)
            body = json.dumps({
                "tenant_id": tenant_region.region_tenant_id,
                "enterprise_id": enterprise_id,
                "container_port": 0,
                "name": name,
                "attr_name": name,
                "attr_value": value,
                "old_env_name": name,
                "env_name": name,
                "env_value": value,
                "scope": "inner",
                "is_change": True,
                "operator": "plugin-install",
            }).encode("utf-8")
            status, result = self._cleanup_control_request(enterprise_id,
                                                           region_name,
                                                           path,
                                                           body,
                                                           ai_platform=True,
                                                           method="POST" if create else "PUT")
            if create and 400 <= status < 500 and "record already exist" in str(result.get("msg", "")):
                # The preceding attempt may have committed before local persistence failed.
                status, _ = self._cleanup_control_request(enterprise_id,
                                                          region_name,
                                                          path,
                                                          body,
                                                          ai_platform=True,
                                                          method="PUT")
            if status != 200:
                raise ValueError()
        except Exception:
            raise ServiceHandleException("AI Engine platform credential unavailable", status_code=503) from None

    def _cleanup_control_request(self,
                                 enterprise_id: str,
                                 region_name: str,
                                 path: str,
                                 body: bytes,
                                 ai_platform: bool = False,
                                 method: str = "POST") -> Tuple[int, Dict[str, Any]]:
        from urllib.parse import urlsplit
        client = None
        response = None
        try:
            region = self.get_region_info(region_name=region_name)
            if ai_platform:
                # This is a platform credential, not a legacy enterprise token.
                endpoint = region.url if region else ""
                token = getattr(region, "token", None) or os.environ.get("REGION_TOKEN", "")
            else:
                endpoint, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region_name)
            origin = urlsplit(endpoint)
            if (not region or endpoint != region.url or origin.scheme != 'https' or not origin.hostname or origin.username
                    or origin.password or origin.query or origin.fragment or origin.path not in ('', '/')):
                raise ValueError()
            config = Configuration(region)
            config.verify_ssl = True
            if not token and not (config.cert_file and config.key_file):
                raise ValueError()
            headers = {'Content-Type': 'application/json'}
            if token:
                headers['Authorization'] = token
            client = self.create_client(config, pools_size=1, maxsize=1)
            response = client.request(method,
                                      endpoint.rstrip('/') + path,
                                      body=body,
                                      headers=headers,
                                      retries=False,
                                      redirect=False,
                                      preload_content=False,
                                      timeout=urllib3.Timeout(connect=5, read=30))
            if ai_platform:
                response.enforce_content_length = True
            limit = 4096 if ai_platform else (32 << 20) + (64 << 10)
            raw = response.read(limit + 1)
            if len(raw) > limit or not 200 <= response.status <= 599:
                raise ValueError()
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise ValueError()
            return response.status, result
        except Exception:
            raise ServiceHandleException("cleanup coordination unavailable", status_code=503) from None
        finally:
            if ai_platform and response is not None:
                try:
                    response.close()
                except Exception:
                    pass
            for resource, method in ((response, 'release_conn'), (client, 'clear')):
                if resource is not None:
                    try:
                        getattr(resource, method)()
                    except Exception:
                        pass

    def make_proxy_http(self, region_service_info: dict) -> Any:
        proxy_info = region_service_info['proxy']
        if proxy_info['type'] == 'http':
            proxy_type = httplib2.socks.PROXY_TYPE_HTTP_NO_TUNNEL
        else:
            raise TypeError("unsupport type: %s" % proxy_info['type'])

        proxy = httplib2.ProxyInfo(proxy_type, proxy_info['host'], proxy_info['port'])
        client = httplib2.Http(proxy_info=proxy, timeout=25)
        return client

    def request_plugin_backend(self,
                               enterprise_id: str,
                               region_name: str,
                               plugin_name: str,
                               method: str,
                               path: str,
                               query: Optional[Dict[str, Any]] = None,
                               body: Optional[Any] = None,
                               headers: Optional[Dict[str, Any]] = None,
                               timeout: Optional[float] = None) -> Tuple[int, Any]:
        """Call a Region plugin backend without accepting an arbitrary URL.

        The caller supplies only a validated relative Region path. Authentication
        is always derived from the server-side Region configuration.
        """
        method = str(method or "").upper()
        if method not in self.PLUGIN_BACKEND_METHODS:
            raise ServiceHandleException(
                msg="unsupported plugin backend method",
                msg_show="不支持的插件后端请求方法",
                status_code=400,
            )
        if not isinstance(plugin_name, str) or not self.PLUGIN_NAME_PATTERN.match(plugin_name):
            raise ServiceHandleException(
                msg="invalid plugin name",
                msg_show="插件名称无效",
                status_code=400,
            )
        if not isinstance(path, str) or not path.startswith("/") or path.startswith("//"):
            raise ServiceHandleException(
                msg="invalid plugin backend path",
                msg_show="插件后端路径无效",
                status_code=400,
            )
        decoded_path = unquote(path)
        path_segments = decoded_path.split("/")
        if "://" in decoded_path or ".." in path_segments or "?" in path or "#" in path or "\\" in path:
            raise ServiceHandleException(
                msg="invalid plugin backend path",
                msg_show="插件后端路径无效",
                status_code=400,
            )

        safe_headers = {
            "Connection": "keep-alive",
            "Content-Type": "application/json",
        }
        for name, value in (headers or {}).items():
            canonical_name = self.PLUGIN_BACKEND_HEADERS.get(str(name).lower())
            if not canonical_name:
                raise ServiceHandleException(
                    msg="unsupported plugin backend header",
                    msg_show="包含不允许的插件后端请求头",
                    status_code=400,
                )
            if not isinstance(value, str) or "\r" in value or "\n" in value:
                raise ServiceHandleException(
                    msg="invalid plugin backend header",
                    msg_show="插件后端请求头无效",
                    status_code=400,
                )
            safe_headers[canonical_name] = value

        region_url, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region_name)
        if settings.MODULES["RegionToken"]:
            safe_headers["Authorization"] = token or ""
        url = "{}/v2/platform/backend/plugins/{}{}".format(region_url.rstrip("/"), quote(plugin_name, safe=""), path)
        safe_query = {key: value for key, value in (query or {}).items() if value is not None}
        if safe_query:
            url = "{}?{}".format(url, urlencode(safe_query, doseq=True))

        request_kwargs = {
            "headers": safe_headers,
            "region": region_name,
            "connect_timeout": 5,
            "timeout": timeout if timeout is not None else 30,
        }
        if body is not None:
            request_kwargs["body"] = json.dumps(body, ensure_ascii=False)
        status, content = self._request(url, method, **request_kwargs)
        return int(status), self._jsondecode(content) if content else None

    def _set_headers(self, token: Optional[str], **kwargs: Any) -> None:
        if settings.MODULES["RegionToken"]:
            if not token:
                if os.environ.get('REGION_TOKEN'):
                    self.default_headers.update({"Authorization": os.environ.get('REGION_TOKEN')})
                else:
                    self.default_headers.update({"Authorization": ""})
            else:
                self.default_headers.update({"Authorization": token})
        if kwargs.get("resource_validation") == "true":
            authz = ConsoleSysConfig.objects.filter(key="AUTHZ_CODE").first()
            if not authz or not authz.value:
                return
            regions = RegionConfig.objects.all()
            actual_cluster = len(regions)
            actual_node = 0
            actual_memory = 0
            enterprise_id = ""
            for region in regions:
                enterprise_id = region.enterprise_id or ""
                res, body = self.get_region_resources(enterprise_id, region=region.region_name)
                if res.get("status") == 200 and body:
                    actual_node += body["bean"]["all_node"]
                    actual_memory += body["bean"]["cap_mem"]
            actual_memory_gb = int(actual_memory / 1024)
            self.default_headers.update({
                "enterprise_id": enterprise_id,
                "info_body": authz.value,
                "actual_cluster": actual_cluster,
                "actual_node": actual_node,
                "actual_memory": actual_memory_gb,
            })

    def __get_tenant_region_info(self, tenant_name: Any, region: str) -> Any:
        if type(tenant_name) is Tenants:
            tenant_name = tenant_name.tenant_name
        tenants = Tenants.objects.filter(tenant_name=tenant_name)
        if tenants:
            tenant = tenants[0]
            tenant_regions = TenantRegionInfo.objects.filter(tenant_id=tenant.tenant_id, region_name=region)
            if not tenant_regions:
                logger.error("tenant {0} is not init in region {1}".format(tenant_name, region))
                raise http.Http404
        else:
            logger.error("team {0} is not found!".format(tenant_name))
            raise http.Http404
        return tenant_regions[0]

    def get_tenant_resources(self, region: str, tenant_name: str, enterprise_id: str) -> Optional[Dict[str, Any]]:
        """获取指定租户的资源使用情况"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/resources?enterprise_id=" + enterprise_id

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region, timeout=10)
        return body

    def get_region_publickey(self, tenant_name: str, region: str, enterprise_id: str,
                             tenant_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        url += "/v2/builder/publickey/" + tenant_id
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def create_tenant(self, region: str, tenant_name: str, tenant_id: str, enterprise_id: str, namespace: str,
                      bind_existing: bool = False) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """创建租户"""
        url, token = self.__get_region_access_info(tenant_name, region)
        cloud_enterprise_id = client_auth_service.get_region_access_enterprise_id_by_tenant(tenant_name, region)
        if cloud_enterprise_id:
            enterprise_id = cloud_enterprise_id
        data = {
            "tenant_id": tenant_id,
            "tenant_name": tenant_name,
            "eid": enterprise_id,
            "namespace": namespace,
            "bind_existing_namespace": bind_existing,
        }
        url += "/v2/tenants"

        self._set_headers(token)
        logger.debug("create tenant url :{0}".format(url))
        try:
            res, body = self._post(url, self.default_headers, region=region, body=json.dumps(data))
            return res, body
        except RegionApiBaseHttpClient.CallApiError as e:
            message = get_exception_message(e)
            if "namespace exists" in message['body'].get('msg', ""):
                raise ErrNamespaceExists()
            return {'status': message['httpcode']}, message['body']

    def delete_tenant(self, region: str, tenant_name: str) -> Optional[Dict[str, Any]]:
        """删除组件"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region)
        return body

    def create_service(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:
        """创建组件"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        # 更新tenant_id 为数据中心tenant_id
        body["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services"

        self._set_headers(token, resource_validation="true")
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(body))
        return body

    def get_vm_recycle_recovery(self, region: str, tenant_name: str, service_alias: str) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        self._set_headers(token)
        url += "/v2/tenants/{}/services/{}/vm-recycle-recovery".format(tenant_region.region_tenant_name, service_alias)
        return self._get(url, self.default_headers, region=region)

    def get_service_info(self, region: str, tenant_name: str, service_alias: str) -> Optional[Dict[str, Any]]:
        """获取组件信息"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def update_service(self, region: str, tenant_name: str, service_alias: str,
                       body: dict) -> Optional[Dict[str, Any]]:
        """更新组件"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias

        self._set_headers(token, resource_validation="true")
        res, body = self._put(url, self.default_headers, region=region, body=json.dumps(body))
        return body

    def delete_service(self, region: str, tenant_name: str, service_alias: str, enterprise_id: str,
                       data: Optional[dict] = None) -> Optional[Dict[str, Any]]:
        """删除组件"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "?enterprise_id=" +
               enterprise_id)

        self._set_headers(token)
        if not data:
            data = {}
        res, body = self._delete(url, self.default_headers, region=region, body=json.dumps(data))
        return body

    def build_service(self, region: str, tenant_name: str, service_alias: str,
                      body: dict) -> Optional[Dict[str, Any]]:
        """组件构建"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/build"

        self._set_headers(token, resource_validation="true")
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(body))
        return body

    def code_check(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:
        """发送代码检测消息"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        # 更新tenant_id 为数据中心tenant_id
        body["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/code-check"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(body))
        return body

    def get_service_language(self, region: str, service_id: str, tenant_name: str) -> Optional[Dict[str, Any]]:
        """获取组件语言"""

        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/builder/codecheck/service/{0}".format(service_id)

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def add_service_dependency(self, region: str, tenant_name: str, service_alias: str,
                               body: dict) -> Optional[Dict[str, Any]]:
        """增加组件依赖"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        # 更新tenant_id 为数据中心tenant_id
        body["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/dependency"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(body))
        return body

    def add_service_dependencys(self, region: str, tenant_name: str, service_alias: str,
                                body: dict) -> Optional[Dict[str, Any]]:
        """增加组件依赖"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        # 更新tenant_id 为数据中心tenant_id
        body["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/dependencys"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(body))
        return body

    def delete_service_dependency(self, region: str, tenant_name: str, service_alias: str,
                                  body: dict) -> Optional[Dict[str, Any]]:
        """取消组件依赖"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        # 更新tenant_id 为数据中心tenant_id
        body["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/dependency"

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region, body=json.dumps(body))
        return body

    def add_service_env(self, region: str, tenant_name: str, service_alias: str,
                        body: dict) -> Optional[Dict[str, Any]]:
        """添加环境变量"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        # 更新tenant_id 为数据中心tenant_id
        body["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/env"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(body))
        return body

    def delete_service_env(self, region: str, tenant_name: str, service_alias: str,
                           body: dict) -> Optional[Dict[str, Any]]:
        """删除环境变量"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        # 更新tenant_id 为数据中心tenant_id
        body["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/env"

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region, body=json.dumps(body))
        return body

    def update_service_env(self, region: str, tenant_name: str, service_alias: str,
                           body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        body["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/env"

        self._set_headers(token)
        res, body = self._put(url, self.default_headers, region=region, body=json.dumps(body))
        return res, body

    def horizontal_upgrade(self, region: str, tenant_name: str, service_alias: str,
                           body: dict) -> Optional[Dict[str, Any]]:
        """组件水平伸缩"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/horizontal"

        self._set_headers(token, resource_validation="true")
        res, body = self._put(url, self.default_headers, region=region, body=json.dumps(body))
        return body

    def vertical_upgrade(self, region: str, tenant_name: str, service_alias: str,
                         body: dict) -> Optional[Dict[str, Any]]:
        """组件垂直伸缩"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/vertical"

        self._set_headers(token, resource_validation="true")
        res, body = self._put(url, self.default_headers, region=region, body=json.dumps(body))
        return body

    def get_vm_live_update_capability(self, region: str, tenant_name: str,
                                      service_alias: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/{}/services/{}/vm-live-update-capability".format(
            tenant_region.region_tenant_name, service_alias)

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def set_vm_fixed_pod_ip(self, region: str, tenant_name: str, service_alias: str,
                            body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/{}/services/{}/vm-network/fixed-ip".format(
            tenant_region.region_tenant_name, service_alias)

        self._set_headers(token, resource_validation="true")
        res, body = self._put(url, self.default_headers, region=region, body=json.dumps(body))
        return res, body

    def change_memory(self, region: str, tenant_name: str, service_alias: str,
                      body: dict) -> Optional[Dict[str, Any]]:
        """根据组件语言设置内存"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/language"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(body))
        return body

    def get_region_labels(self, region: str, tenant_name: str) -> Optional[Dict[str, Any]]:
        """获取数据中心可用的标签"""

        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/resources/labels"

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def addServiceNodeLabel(self, region: str, tenant_name: str, service_alias: str,
                            body: dict) -> Optional[Dict[str, Any]]:
        """添加组件对应的节点标签"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/label"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def deleteServiceNodeLabel(self, region: str, tenant_name: str, service_alias: str,
                               body: dict) -> Optional[Dict[str, Any]]:
        """删除组件对应的节点标签"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/label"

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, json.dumps(body), region=region)
        return body

    def add_service_state_label(self, region: str, tenant_name: str, service_alias: str,
                                body: dict) -> Optional[Dict[str, Any]]:
        """添加组件有无状态标签"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/label"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, body, region=region)
        return body

    def update_service_state_label(self, region: str, tenant_name: str, service_alias: str,
                                   body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """修改组件有无状态标签"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/label"

        self._set_headers(token)
        res, body = self._put(url, self.default_headers, json.dumps(body), region=region)
        return res, body

    def get_service_pods(self, region: str, tenant_name: str, service_alias: str, enterprise_id: str,
                         polling: bool = False) -> Optional[Dict[str, Any]]:
        """获取组件pod信息"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/pods?enterprise_id=" +
               enterprise_id)

        self._set_headers(token)
        kwargs = {"region": region, "timeout": 15}
        if polling:
            kwargs.update({"connect_timeout": 3, "timeout": 8, "retries": 0})
        res, body = self._get(url, self.default_headers, None, **kwargs)
        return body

    def get_dynamic_services_pods(self, region: str, tenant_name: str,
                                  services_ids: Any) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/pods?service_ids={}".format(",".join(services_ids))
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region, timeout=15)
        return body

    def get_services_pod_nums(self, region: str, tenant_name: str,
                              service_ids: List[str]) -> Optional[Dict[str, int]]:
        if not service_ids:
            return {}
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/pod_nums?service_ids={}".format(
            ",".join(service_ids))
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region, timeout=3)
        if res.get("status") == 200 and isinstance(body, dict) and isinstance(body.get("bean"), dict):
            return body["bean"]
        return None

    def pod_detail(self, region: str, tenant_name: str, service_alias: str,
                   pod_name: str) -> Optional[Dict[str, Any]]:
        """获取组件pod信息"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/pods/" + pod_name +
               "/detail")

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, None, region=region)
        return body

    def add_service_port(self, region: str, tenant_name: str, service_alias: str,
                         body: dict) -> Optional[Dict[str, Any]]:
        """添加组件端口"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        port_list = body["port"]
        for port in port_list:
            port["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/ports"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def update_service_port(self, region: str, tenant_name: str, service_alias: str,
                            body: dict) -> Optional[Dict[str, Any]]:
        """更新组件端口"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        port_list = body["port"]
        for port in port_list:
            port["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/ports"

        self._set_headers(token)
        res, body = self._put(url, self.default_headers, json.dumps(body), region=region)
        return body

    def delete_service_port(self, region: str, tenant_name: str, service_alias: str, port: int, enterprise_id: str,
                            body: dict = {}) -> Optional[Dict[str, Any]]:
        """删除组件端口"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/ports/" + str(
            port) + "?enterprise_id=" + enterprise_id

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, json.dumps(body), region=region)
        return body

    def manage_inner_port(self, region: str, tenant_name: str, service_alias: str, port: int,
                          body: dict) -> Optional[Dict[str, Any]]:
        """打开关闭对内端口"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/ports/" + str(
            port) + "/inner"

        self._set_headers(token)
        res, body = self._put(url, self.default_headers, json.dumps(body), region=region)
        return body

    def api_gateway_manage_outer_port(self, region: str, tenant_name: str, service_alias: str, port: int,
                                      body: Any) -> Optional[Dict[str, Any]]:
        """打开关闭对外端口"""
        try:
            url, token = self.__get_region_access_info(tenant_name, region)
            tenant_region = self.__get_tenant_region_info(tenant_name, region)
            url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/ports/" + str(
                port) + "/outer"

            self._set_headers(token)
            res, body = self._put(url, self.default_headers, json.dumps(body), region=region)
            return body
        except RegionApiBaseHttpClient.CallApiError as e:
            message = e.body.get("msg")
            if message and message.find("do not allow operate outer port for thirdpart domain endpoints") >= 0:
                raise ServiceHandleException(
                    status_code=400,
                    msg="do not allow operate outer port for thirdpart domain endpoints",
                    msg_show="该第三方组件具有域名类实例，暂不支持开放网关访问")
            else:
                raise e

    def manage_outer_port(self, region: str, tenant_name: str, service_alias: str, port: int,
                          body: Any) -> Optional[Dict[str, Any]]:
        """打开关闭对外端口"""
        try:
            url, token = self.__get_region_access_info(tenant_name, region)
            tenant_region = self.__get_tenant_region_info(tenant_name, region)
            url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/ports/" + str(
                port) + "/outer"

            self._set_headers(token)
            res, body = self._put(url, self.default_headers, json.dumps(body), region=region)
            return body
        except RegionApiBaseHttpClient.CallApiError as e:
            message = e.body.get("msg")
            if message and message.find("do not allow operate outer port for thirdpart domain endpoints") >= 0:
                raise ServiceHandleException(
                    status_code=400,
                    msg="do not allow operate outer port for thirdpart domain endpoints",
                    msg_show="该第三方组件具有域名类实例，暂不支持开放网关访问")
            else:
                raise e

    def update_service_probec(self, region: str, tenant_name: str, service_alias: str,
                              body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """更新组件探针信息"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        body["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/probe"

        self._set_headers(token)
        res, body = self._put(url, self.default_headers, json.dumps(body), region=region)
        return res, body

    def add_service_probe(self, region: str, tenant_name: str, service_alias: str,
                          body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """添加组件探针信息"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        body["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/probe"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return res, body

    def delete_service_probe(self, region: str, tenant_name: str, service_alias: str,
                             body: dict) -> Optional[Dict[str, Any]]:
        """删除组件探针信息"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/probe"

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, json.dumps(body), region=region)
        return body

    def restart_service(self, region: str, tenant_name: str, service_alias: str,
                        body: dict) -> Optional[Dict[str, Any]]:
        """重启组件"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/restart"

        self._set_headers(token, resource_validation="true")
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def rollback(self, region: str, tenant_name: str, service_alias: str,
                 body: dict) -> Optional[Dict[str, Any]]:
        """组件版本回滚"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/rollback"

        self._set_headers(token, resource_validation="true")
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def start_service(self, region: str, tenant_name: str, service_alias: str,
                      body: dict) -> Optional[Dict[str, Any]]:
        """启动组件"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/start"

        self._set_headers(token, resource_validation="true")
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def pause_service(self, region: str, tenant_name: str, service_alias: str,
                      body: dict) -> Optional[Dict[str, Any]]:
        """挂起组件"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/pause"

        self._set_headers(token, resource_validation="true")
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def un_pause_service(self, region: str, tenant_name: str, service_alias: str,
                         body: dict) -> Optional[Dict[str, Any]]:
        """恢复组件"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/un_pause"

        self._set_headers(token, resource_validation="true")
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def stop_service(self, region: str, tenant_name: str, service_alias: str,
                     body: dict) -> Optional[Dict[str, Any]]:
        """关闭组件"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/stop"

        self._set_headers(token, resource_validation="true")
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def upgrade_service(self, region: str, tenant_name: str, service_alias: str,
                        body: dict) -> Optional[Dict[str, Any]]:
        """升级组件"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/upgrade"

        self._set_headers(token, resource_validation="true")
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def check_service_status(self, region: str, tenant_name: str, service_alias: str, enterprise_id: str,
                             polling: bool = False) -> Optional[Dict[str, Any]]:
        """获取单个组件状态"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias +
               "/status?enterprise_id=" + enterprise_id)

        self._set_headers(token)
        kwargs: Dict[str, Any] = {"region": region}
        if polling:
            kwargs.update({"connect_timeout": 3, "timeout": 5, "retries": 0})
        res, body = self._get(url, self.default_headers, **kwargs)
        return body

    def get_user_service_abnormal_status(self, region: str, enterprise_id: str, timeout: int = 2, retries: int = 2,
                                         connect_timeout: Optional[int] = None) -> Optional[Dict[str, Any]]:
        """获取用户所有组件异常状态"""
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/enterprise/" + enterprise_id + "/abnormal_status"
        self._set_headers(region_info.token)
        kwargs = {"region": region, "timeout": timeout, "retries": retries}
        if connect_timeout is not None:
            kwargs["connect_timeout"] = connect_timeout
        res, body = self._get(url, self.default_headers, **kwargs)
        if res.get("status") == 200 and isinstance(body, dict):
            return body
        return None

    def get_volume_options(self, region: str, tenant_name: str) -> Optional[Dict[str, Any]]:
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        url = uri_prefix + "/v2/volume-options"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def get_chart_information(self, region: str, tenant_name: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        url = uri_prefix + "/v2/helm/get_chart_information"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region, body=json.dumps(data), timeout=300)
        return res, body

    def check_helm_app(self, region: str, tenant_name: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        url = uri_prefix + "/v2/helm/check_helm_app"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region, body=json.dumps(data), timeout=300)
        return res, body

    def get_yaml_by_chart(self, region: str, tenant_name: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        url = uri_prefix + "/v2/helm/get_chart_yaml"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region, body=json.dumps(data), timeout=300)
        return res, body

    def get_upload_chart_information(self, region: str, tenant_name: str,
                                     event_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        url = uri_prefix + "/v2/helm/get_upload_chart_information?event_id={}".format(event_id)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def check_upload_chart(self, region: str, tenant_name: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        url = uri_prefix + "/v2/helm/check_upload_chart"
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(data))
        return res, body

    def get_upload_chart_resource(self, region: str, tenant_name: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        url = uri_prefix + "/v2/helm/get_upload_chart_resource"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region, body=json.dumps(data))
        return res, body

    def import_upload_chart_resource(self, region: str, tenant_name: str,
                                     data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        url = uri_prefix + "/v2/helm/import_upload_chart_resource"
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(data))
        return res, body

    def get_upload_chart_value(self, region: str, tenant_name: str,
                               event_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        url = uri_prefix + "/v2/helm/get_upload_chart_value?event_id={}".format(event_id)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def get_service_volumes_status(self, region: str, tenant_name: str,
                                   service_alias: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        tenant_name = tenant_region.region_tenant_name
        url = uri_prefix + "/v2/tenants/{0}/services/{1}/volumes-status".format(tenant_name, service_alias)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def get_service_volumes(self, region: str, tenant_name: str, service_alias: str,
                            enterprise_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        tenant_name = tenant_region.region_tenant_name
        url = uri_prefix + "/v2/tenants/{0}/services/{1}/volumes?enterprise_id={2}".format(
            tenant_name, service_alias, enterprise_id)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def add_service_volumes(self, region: str, tenant_name: str, service_alias: str,
                            body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        tenant_name = tenant_region.region_tenant_name
        url = uri_prefix + "/v2/tenants/{0}/services/{1}/volumes".format(tenant_name, service_alias)
        self._set_headers(token)
        return self._post(url, self.default_headers, json.dumps(body), region=region)

    def delete_service_volumes(self, region: str, tenant_name: str, service_alias: str, volume_name: str,
                               enterprise_id: str, body: dict = {}) -> Tuple[Any, Optional[Dict[str, Any]]]:
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        tenant_name = tenant_region.region_tenant_name
        url = uri_prefix + "/v2/tenants/{0}/services/{1}/volumes/{2}?enterprise_id={3}".format(
            tenant_name, service_alias, volume_name, enterprise_id)
        self._set_headers(token)
        return self._delete(url, self.default_headers, json.dumps(body), region=region)

    def upgrade_service_volumes(self, region: str, tenant_name: str, service_alias: str,
                                body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        tenant_name = tenant_region.region_tenant_name
        url = uri_prefix + "/v2/tenants/{0}/services/{1}/volumes".format(tenant_name, service_alias)
        self._set_headers(token)
        return self._put(url, self.default_headers, json.dumps(body), region=region)

    def get_service_dep_volumes(self, region: str, tenant_name: str, service_alias: str,
                                enterprise_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        tenant_name = tenant_region.region_tenant_name
        url = uri_prefix + "/v2/tenants/{0}/services/{1}/depvolumes?enterprise_id={2}".format(
            tenant_name, service_alias, enterprise_id)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def add_service_dep_volumes(self, region: str, tenant_name: str, service_alias: str,
                                body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """ Add dependent volumes """
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        tenant_name = tenant_region.region_tenant_name
        url = uri_prefix + "/v2/tenants/{0}/services/{1}/depvolumes".format(tenant_name, service_alias)
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return res, body

    def delete_service_dep_volumes(self, region: str, tenant_name: str, service_alias: str,
                                   body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """ Delete dependent volume"""
        uri_prefix, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        tenant_name = tenant_region.region_tenant_name
        url = uri_prefix + "/v2/tenants/{0}/services/{1}/depvolumes".format(tenant_name, service_alias)
        self._set_headers(token)
        return self._delete(url, self.default_headers, json.dumps(body), region=region)

    def add_service_volume(self, region: str, tenant_name: str, service_alias: str,
                           body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """添加组件持久化目录"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/volume"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return res, body

    def delete_service_volume(self, region: str, tenant_name: str, service_alias: str,
                              body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """删除组件持久化目录"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/volume"

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, json.dumps(body), region=region)
        return res, body

    def add_service_volume_dependency(self, region: str, tenant_name: str, service_alias: str,
                                      body: dict) -> Optional[Dict[str, Any]]:
        """添加组件持久化挂载依赖"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/volume-dependency"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def delete_service_volume_dependency(self, region: str, tenant_name: str, service_alias: str,
                                         body: dict) -> Optional[Dict[str, Any]]:
        """删除组件持久化挂载依赖"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/volume-dependency"

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, json.dumps(body), region=region)
        return body

    def service_status(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:
        """获取多个组件的状态"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services_status"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(body), timeout=20)
        return body

    def watch_operator_managed(self, region_name: str, tenant_name: str,
                               region_app_id: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/apps/{}/watch_operator_managed".format(tenant_region.region_tenant_name, region_app_id)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return body

    def get_enterprise_running_services(self, enterprise_id: str, region: str, test: bool = False, timeout: int = 10,
                                        retries: int = 2, connect_timeout: Optional[int] = None) -> Optional[Dict[str, Any]]:
        if test:
            self.get_enterprise_api_version_v2(enterprise_id, region=region)
        url, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region)
        url = url + "/v2/enterprise/" + enterprise_id + "/running-services"
        self._set_headers(token)
        kwargs = {"region": region, "timeout": timeout, "retries": retries}
        if connect_timeout is not None:
            kwargs["connect_timeout"] = connect_timeout
        res, body = self._get(url, self.default_headers, **kwargs)
        if res.get("status") == 200 and isinstance(body, dict):
            return body
        return None

    def get_docker_log_instance(self, region: str, tenant_name: str, service_alias: str,
                                enterprise_id: str) -> Optional[Dict[str, Any]]:
        """获取日志实体"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias +
               "/log-instance?enterprise_id=" + enterprise_id)

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def get_service_logs(self, region: str, tenant_name: str, service_alias: str,
                         rows: int) -> Optional[Dict[str, Any]]:
        """获取组件日志"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/{0}/services/{1}/logs?rows={2}".format(tenant_region.region_tenant_name, service_alias, rows)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def get_service_log_files(self, region: str, tenant_name: str, service_alias: str,
                              enterprise_id: str) -> Optional[Dict[str, Any]]:
        """获取组件日志文件列表"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias +
               "/log-file?enterprise_id=" + enterprise_id)

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def get_event_log(self, region: str, tenant_name: str, service_alias: str,
                      body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取事件日志"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/event-log"
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(body), timeout=10)
        return res, body

    def get_target_events_list(self, region: str, tenant_name: str, target: str, target_id: str, page: int,
                               page_size: int, polling: bool = False) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取作用对象事件日志列表"""
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/events" + "?target={0}&target-id={1}&page={2}&size={3}".format(target, target_id, page, page_size)
        self._set_headers(token)
        kwargs = {"region": region, "timeout": 20}
        if polling:
            kwargs.update({"connect_timeout": 3, "timeout": 8, "retries": 0})
        res, body = self._get(url, self.default_headers, **kwargs)
        return res, body

    def get_myteams_events_list(self, region: str, enterprise_id: str, tenant: str, tenant_id_list: Any, page: int,
                                page_size: int) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取所有团队日志列表"""
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/events/myteam" + "?tenant={0}&tenant_ids={1}&page={2}&size={3}".format(
            tenant, tenant_id_list, page, page_size)
        res, body = self._get(url, self.default_headers, region=region, timeout=3)
        return res, body

    def get_events_log(self, tenant_name: str, region: str,
                       event_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取作用对象事件日志内容"""
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/events/" + event_id + "/log"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def get_api_version(self, url: str, token: str, region: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取api版本"""
        url += "/v2/show"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def get_api_version_v2(self, tenant_name: str, region_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取api版本-v2"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/show"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def get_enterprise_api_version_v2(self, enterprise_id: str, region: str,
                                      **kwargs: Any) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取api版本-v2"""
        kwargs.setdefault("retries", 1)
        kwargs.setdefault("timeout", 1)
        url, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region)
        url += "/v2/show"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region, **kwargs)
        return res, body

    def get_region_tenants_resources(self, region: str, data: dict,
                                     enterprise_id: str = "") -> Optional[Dict[str, Any]]:
        """获取租户在数据中心下的资源使用情况"""
        url, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region)
        url += "/v2/resources/tenants"
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(data), region=region, timeout=15.0)
        return body

    def get_service_resources(self, tenant_name: str, region: str, data: dict) -> Optional[Dict[str, Any]]:
        """获取一批组件的资源使用情况"""
        url, token = self.__get_region_access_info(tenant_name, region)
        url += "/v2/resources/services"
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(data), region=region, timeout=10.0)
        return body

    # v3.5版本后弃用
    def share_clound_service(self, region: str, tenant_name: str,
                             body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """分享应用到云市"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/cloud-share"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(body))
        return res, body

    # v3.5版本新加可用
    def share_service(self, region: str, tenant_name: str, service_alias: str,
                      body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """分享应用"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = "{0}/v2/tenants/{1}/services/{2}/share".format(url, tenant_region.region_tenant_name, service_alias)
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(body))
        return res, body

    def create_vm_export(self, region: str, tenant_name: str, service_alias: str,
                         body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """创建 VM live export"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = "{0}/v2/tenants/{1}/services/{2}/vm-exports".format(url, tenant_region.region_tenant_name, service_alias)
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(body))
        return res, body

    def vm_delivery_capture(self, region: str, tenant_name: str, service_alias: str,
                            name: str, action: str, body: Optional[dict] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """Bounded control requests; the Region builder performs disk I/O."""
        method = {'prepare': self._put, 'status': self._get, 'image': self._post, 'release': self._delete}.get(action)
        if method is None:
            raise ValueError('invalid VM delivery action')
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = '{0}/v2/tenants/{1}/services/{2}/vm-delivery-captures/{3}'.format(
            url, tenant_region.region_tenant_name, service_alias, name)
        self._set_headers(token)
        return method(url, self.default_headers, region=region, body=json.dumps(body) if body is not None else None,
                      connect_timeout=3, timeout=8, retries=0)

    def get_vm_export(self, region: str, tenant_name: str, service_alias: str,
                      export_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """查询 VM live export"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = "{0}/v2/tenants/{1}/services/{2}/vm-exports/{3}".format(
            url, tenant_region.region_tenant_name, service_alias, export_name)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def share_service_result(self, region: str, tenant_name: str, service_alias: str,
                             region_share_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """查询分享应用状态"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = "{0}/v2/tenants/{1}/services/{2}/share/{3}".format(url, tenant_region.region_tenant_name, service_alias,
                                                                 region_share_id)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def share_plugin(self, region_name: str, tenant_name: str, plugin_id: str,
                     body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """分享插件"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = "{0}/v2/tenants/{1}/plugins/{2}/share".format(url, tenant_region.region_tenant_name, plugin_id)
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region_name, body=json.dumps(body))
        return res, body

    def share_plugin_result(self, region_name: str, tenant_name: str, plugin_id: str,
                            region_share_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """查询分享插件状态"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = "{0}/v2/tenants/{1}/plugins/{2}/share/{3}".format(url, tenant_region.region_tenant_name, plugin_id,
                                                                region_share_id)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def bindDomain(self, region: str, tenant_name: str, service_alias: str,
                   body: dict) -> Optional[Dict[str, Any]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        body["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/domains"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def unbindDomain(self, region: str, tenant_name: str, service_alias: str,
                     body: dict) -> Optional[Dict[str, Any]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/domains/" +
               body["domain"])
        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, json.dumps(body), region=region)
        return body

    def list_gateway_http_route(self, region: str, tenant_name: str, namespace: str,
                                region_app_id: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/batch-gateway-http-route?namespace={0}&app_id={1}".format(
            namespace, region_app_id)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def get_gateway_certificate(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/gateway-certificate"
        res, body = self._get(url, self.default_headers, json.dumps(body), region=region)
        return body

    def create_gateway_certificate(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/gateway-certificate"
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def update_gateway_certificate(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/gateway-certificate"
        res, body = self._put(url, self.default_headers, json.dumps(body), region=region)
        return body

    def delete_gateway_certificate(self, region: str, tenant_name: str, namespace: str,
                                   name: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/gateway-certificate?namespace={0}&name={1}".format(namespace, name)
        res, body = self._delete(url, self.default_headers, region=region)
        return body

    def list_gateway_client_cas(self, region: str, tenant_name: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/gateway-client-ca"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def create_gateway_client_ca(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/gateway-client-ca"
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def update_gateway_client_ca(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/gateway-client-ca"
        self._set_headers(token)
        res, body = self._put(url, self.default_headers, json.dumps(body), region=region)
        return body

    def delete_gateway_client_ca(self, region: str, tenant_name: str, name: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/gateway-client-ca?name=" + quote(name, safe="")
        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region)
        return body

    def get_gateway_http_route(self, region: str, tenant_name: str, namespace: str,
                               name: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/gateway-http-route?namespace={0}&name={1}".format(namespace, name)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def add_gateway_http_route(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/gateway-http-route"
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def update_gateway_http_route(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/gateway-http-route"
        res, body = self._put(url, self.default_headers, json.dumps(body), region=region)
        return body

    def delete_gateway_http_route(self, region: str, tenant_name: str, namespace: str, name: str,
                                  region_app_id: str, operator: str = "") -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/gateway-http-route?namespace={0}&name={1}&app_id={2}&operator={3}".format(
            namespace, name, region_app_id, quote(operator or "", safe=""))
        res, body = self._delete(url, self.default_headers, region=region)
        return body

    def bind_http_domain(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        body["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_name + "/http-rule"
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def update_http_domain(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        body["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_name + "/http-rule"

        self._set_headers(token)
        res, body = self._put(url, self.default_headers, json.dumps(body), region=region)
        return body

    def delete_http_domain(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/http-rule"

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, json.dumps(body), region=region)
        return body

    def bindTcpDomain(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        body["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_name + "/tcp-rule"
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def create_http_limiting_policy(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/http-limiting-policy"
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def update_http_limiting_policy(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/http-limiting-policy"

        self._set_headers(token)
        res, body = self._put(url, self.default_headers, json.dumps(body), region=region)
        return body

    def delete_http_limiting_policy(self, region: str, tenant_name: str,
                                    limiting_policy_name: str) -> Optional[Dict[str, Any]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/http-limiting-policy?limiting_policy_name={}".format(limiting_policy_name)

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region)
        return body

    def updateTcpDomain(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        body["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_name + "/tcp-rule"

        self._set_headers(token)
        res, body = self._put(url, self.default_headers, json.dumps(body), region=region)
        return body

    def unbindTcpDomain(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_name + "/tcp-rule"

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, json.dumps(body), region=region)
        return body

    def get_ips(self, region: str, tenant_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/gateway/ips"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def pluginServiceRelation(self, region: str, tenant_name: str, service_alias: str,
                              body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/plugin"

        self._set_headers(token)
        return self._post(url, self.default_headers, json.dumps(body), region=region)

    def delPluginServiceRelation(self, region: str, tenant_name: str, plugin_id: str,
                                 service_alias: str) -> Tuple[Any, Optional[Dict[str, Any]]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/plugin/" + plugin_id

        self._set_headers(token)
        return self._delete(url, self.default_headers, None, region=region)

    def updatePluginServiceRelation(self, region: str, tenant_name: str, service_alias: str,
                                    body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)

        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/plugin"

        self._set_headers(token)
        return self._put(url, self.default_headers, json.dumps(body), region=region)

    def postPluginAttr(self, region: str, tenant_name: str, service_alias: str, plugin_id: str,
                       body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/plugin/" + plugin_id +
               "/setenv")

        self._set_headers(token)
        return self._post(url, self.default_headers, json.dumps(body), region=region)

    def putPluginAttr(self, region: str, tenant_name: str, service_alias: str, plugin_id: str,
                      body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)

        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/plugin/" + plugin_id +
               "/upenv")

        self._set_headers(token)
        return self._put(url, self.default_headers, json.dumps(body), region=region)

    def create_plugin(self, region: str, tenant_name: str,
                      body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """创建数据中心端插件"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/plugin"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return res, body

    def build_plugin(self, region: str, tenant_name: str, plugin_id: str,
                     body: dict) -> Optional[Dict[str, Any]]:
        """创建数据中心端插件"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/{0}/plugin/{1}/build".format(tenant_region.region_tenant_name, plugin_id)

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def get_build_status(self, region: str, tenant_name: str, plugin_id: str,
                         build_version: str) -> Optional[Dict[str, Any]]:
        """获取插件构建状态"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/{0}/plugin/{1}/build-version/{2}".format(tenant_region.region_tenant_name, plugin_id,
                                                                          build_version)

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def get_plugin_event_log(self, region: str, tenant_name: str, data: dict) -> Optional[Dict[str, Any]]:
        """获取插件日志信息"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/{0}/event-log".format(tenant_region.region_tenant_name)
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(data), region=region)
        return body

    def delete_plugin_version(self, region: str, tenant_name: str, plugin_id: str,
                              build_version: str) -> Optional[Dict[str, Any]]:
        """删除插件某个版本信息"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)

        url = url + "/v2/tenants/{0}/plugin/{1}/build-version/{2}".format(tenant_region.region_tenant_name, plugin_id,
                                                                          build_version)

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region)
        return body

    def get_query_data(self, region: str, tenant_name: str,
                       params: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取监控数据"""
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/api/v1/query" + params
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region, timeout=10, retries=1)
        return res, body

    def get_query_range_data(self, region: str, tenant_name: str, params: str, timeout: int = 10, retries: int = 1,
                             connect_timeout: Optional[int] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取监控数据"""
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/api/v1/query_range" + params
        self._set_headers(token)
        kwargs = {"region": region, "timeout": timeout, "retries": retries}
        if connect_timeout is not None:
            kwargs["connect_timeout"] = connect_timeout
        res, body = self._get(url, self.default_headers, **kwargs)
        return res, body

    def get_query_service_access(self, region: str, tenant_name: str,
                                 params: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取团队下组件访问量排序"""

        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/api/v1/query" + params
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region, timeout=10, retries=1)
        return res, body

    def get_query_domain_access(self, region: str, tenant_name: str,
                                params: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取团队下域名访问量排序"""

        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/api/v1/query" + params
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region, timeout=10, retries=1)
        return res, body

    def get_service_publish_status(self, region: str, tenant_name: str, service_key: str,
                                   app_version: str) -> Tuple[Any, Optional[Dict[str, Any]]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/builder/publish/service/{0}/version/{1}".format(service_key, app_version)

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def get_tenant_events(self, region: str, tenant_name: str, event_ids: Any) -> Optional[Dict[str, Any]]:
        """获取多个事件的状态"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/event"

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region, body=json.dumps({"event_ids": event_ids}), timeout=10)
        return body

    def get_events_by_event_ids(self, region_name: str, event_ids: Any) -> Optional[Dict[str, Any]]:
        """获取多个event的事件"""
        region_info = self.get_region_info(region_name)
        url = region_info.url + "/v2/event"
        self._set_headers(region_info.token)
        res, body = self._get(
            url, self.default_headers, region=region_name, body=json.dumps({"event_ids": event_ids}), timeout=10)
        return body

    def __get_region_access_info(self, tenant_name: Any, region: str) -> Tuple[str, str]:
        """获取一个团队在指定数据中心的身份认证信息"""
        # 根据团队名获取其归属的企业在指定数据中心的访问信息
        token = None
        if tenant_name:
            if type(tenant_name) is Tenants:
                tenant_name = tenant_name.tenant_name
            url, token = client_auth_service.get_region_access_token_by_tenant(tenant_name, region)
        # 如果团队所在企业所属数据中心信息不存在则使用通用的配置(兼容未申请数据中心token的企业)
        # 管理后台数据需要及时生效，对于数据中心的信息查询使用直接查询原始数据库
        region_info = self.get_region_info(region_name=region)
        if region_info is None:
            raise err_region_not_found
        url = region_info.url
        if not token:
            token = region_info.token
        else:
            token = "Token {}".format(token)
        return url, token

    def __get_region_access_info_by_enterprise_id(self, enterprise_id: str, region: str) -> Tuple[str, str]:
        url, token = client_auth_service.get_region_access_token_by_enterprise_id(enterprise_id, region)
        # 管理后台数据需要及时生效，对于数据中心的信息查询使用直接查询原始数据库
        region_info = self.get_region_info(region_name=region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        if not token:
            token = region_info.token
        else:
            token = "Token {}".format(token)
        return url, token

    def get_protocols(self, region: str, tenant_name: str) -> Optional[Dict[str, Any]]:
        """
        @ 获取当前数据中心支持的协议
        """
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/protocols"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def get_region_info(self, region_name: str) -> Any:
        configs = RegionConfig.objects.filter(region_name=region_name)
        if configs:
            return configs[0]
        return None

    def get_enterprise_region_info(self, eid: str, region: str) -> Any:
        configs = RegionConfig.objects.filter(enterprise_id=eid, region_name=region)
        if configs:
            return configs[0]
        else:
            configs = RegionConfig.objects.filter(enterprise_id=eid, region_id=region)
            if configs:
                return configs[0]
        return None

    def get_tenant_image_repositories(self, region: str, tenant_name: str,
                                      namespace: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """组件源检测"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/image-repositories?namespace={}".format(namespace)

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region, timeout=20)
        return res, body

    def get_tenant_image_tags(self, region: str, tenant_name: str,
                              repository: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """组件源检测"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/image-tags?repository={}".format(repository)

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region, timeout=20)
        return res, body

    def service_source_check(self, region: str, tenant_name: str,
                             body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """组件源检测"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/servicecheck"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(body))
        return res, body

    def get_service_check_info(self, region: str, tenant_name: str,
                               uuid: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """组件源检测信息获取"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/servicecheck/" + str(uuid)

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def service_chargesverify(self, region: str, tenant_name: str,
                              data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """组件扩大资源申请接口"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name +
               "/chargesverify?quantity={0}&reason={1}&eid={2}".format(data["quantity"], data["reason"], data["eid"]))
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region, body=json.dumps(data))
        return res, body

    def update_plugin_info(self, region: str, tenant_name: str, plugin_id: str,
                           data: dict) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url += "/v2/tenants/{0}/plugin/{1}".format(tenant_region.region_tenant_name, plugin_id)
        self._set_headers(token)
        res, body = self._put(url, self.default_headers, json.dumps(data), region=region)
        return body

    def delete_plugin(self, region: str, tenant_name: str,
                      plugin_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url += "/v2/tenants/{0}/plugin/{1}".format(tenant_region.region_tenant_name, plugin_id)
        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region)
        return res, body

    def install_service_plugin(self, region: str, tenant_name: str, service_alias: str,
                               body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/plugin"

        self._set_headers(token)
        return self._post(url, self.default_headers, json.dumps(body), region=region)

    def uninstall_service_plugin(self, region: str, tenant_name: str, plugin_id: str, service_alias: str,
                                 body: dict = {}) -> Tuple[Any, Optional[Dict[str, Any]]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/plugin/" + plugin_id
        self._set_headers(token)
        return self._delete(url, self.default_headers, json.dumps(body), region=region)

    def update_plugin_service_relation(self, region: str, tenant_name: str, service_alias: str,
                                       body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)

        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/plugin"

        self._set_headers(token)
        return self._put(url, self.default_headers, json.dumps(body), region=region)

    def update_service_plugin_config(self, region: str, tenant_name: str, service_alias: str, plugin_id: str,
                                     body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)

        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/plugin/" + plugin_id +
               "/upenv")

        self._set_headers(token)
        return self._put(url, self.default_headers, json.dumps(body), region=region)

    def get_services_pods(self, region: str, tenant_name: str, service_id_list: list,
                          enterprise_id: str) -> Optional[Dict[str, Any]]:
        """获取多个组件的pod信息"""
        service_ids = ",".join(service_id_list)
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/pods?enterprise_id=" + enterprise_id +
               "&service_ids=" + service_ids)

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, None, region=region, timeout=10)
        return body

    def share_delivery_artifact(self, region: str, enterprise_id: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region)
        self._set_headers(token)
        return self._post(url + "/v2/app/delivery-artifacts", self.default_headers, region=region,
                          body=json.dumps(data).encode("utf-8"))

    def delivery_artifact_status(self, region: str, enterprise_id: str, share_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region)
        self._set_headers(token)
        return self._get(url + "/v2/app/delivery-artifacts/" + share_id, self.default_headers, region=region)

    def export_app(self, region: str, enterprise_id: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """导出应用"""
        url, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region)
        url += "/v2/app/export"
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(data).encode('utf-8'))
        return res, body

    def get_app_export_status(self, region: str, enterprise_id: str,
                              event_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """查询应用导出状态"""
        url, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region)
        url = url + "/v2/app/export/" + event_id
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def import_app_2_enterprise(self, region: str, enterprise_id: str,
                                data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """ import app to enterprise"""
        url, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region)
        url += "/v2/app/import"
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(data))
        return res, body

    def import_app(self, region: str, tenant_name: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """导入应用"""
        url, token = self.__get_region_access_info(tenant_name, region)
        url += "/v2/app/import"
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(data))
        return res, body

    def get_app_import_status(self, region: str, tenant_name: str,
                              event_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """查询导入状态"""
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/app/import/" + event_id
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def get_enterprise_app_import_status(self, region: str, eid: str,
                                         event_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info_by_enterprise_id(eid, region)
        url = url + "/v2/app/import/" + event_id
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region, timeout=600)
        return res, body

    def get_enterprise_import_file_dir(self, region: str, eid: str,
                                       event_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info_by_enterprise_id(eid, region)
        url = url + "/v2/app/import/ids/" + event_id
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def get_import_file_dir(self, region: str, tenant_name: str,
                            event_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """查询导入目录"""
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/app/import/ids/" + event_id
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def delete_enterprise_import(self, region: str, eid: str,
                                 event_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info_by_enterprise_id(eid, region)
        url = url + "/v2/app/import/" + event_id
        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region)
        return res, body

    def delete_import(self, region: str, tenant_name: str,
                      event_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """删除导入"""
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/app/import/" + event_id
        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region)
        return res, body

    def create_import_file_dir(self, region: str, tenant_name: str,
                               event_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """创建导入目录"""
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/app/import/ids/" + event_id
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region)
        return res, body

    def delete_enterprise_import_file_dir(self, region: str, eid: str,
                                          event_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info_by_enterprise_id(eid, region)
        url = url + "/v2/app/import/ids/" + event_id
        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region)
        return res, body

    def delete_import_file_dir(self, region: str, tenant_name: str,
                               event_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """删除导入目录"""
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/app/import/ids/" + event_id
        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region)
        return res, body

    def create_upload_file_dir(self, region: str, tenant_name: str,
                               event_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """创建上传文件目录"""
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/app/upload/events/" + event_id
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region)
        return res, body

    def get_upload_file_dir(self, region: str, tenant_name: str,
                            event_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """查询上传文件目录"""
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/app/upload/events/" + event_id
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def delete_upload_file_dir(self, region: str, tenant_name: str,
                               event_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """删除上传文件目录"""
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/app/upload/events/" + event_id
        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region)
        return res, body

    def update_upload_file_dir(self, region: str, tenant_name: str, event_id: str,
                               component_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """更新上传文件目录"""
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/app/upload/events/" + event_id + "/component_id/" + component_id
        self._set_headers(token)
        res, body = self._put(url, self.default_headers, region=region)
        return res, body

    def load_tar_image(self, region: str, tenant_name: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """开始异步解析tar包镜像"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/image/load"
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(data))
        return res, body

    def get_tar_load_result(self, region: str, tenant_name: str,
                            load_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """查询tar包解析结果(包含镜像列表)"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/image/load/" + load_id
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def backup_group_apps(self, region: str, tenant_name: str, body: dict) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/groupapp/backups"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(body))
        return body

    def get_backup_status_by_backup_id(self, region: str, tenant_name: str,
                                       backup_id: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/groupapp/backups/" + str(backup_id)

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def delete_backup_by_backup_id(self, region: str, tenant_name: str,
                                   backup_id: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/groupapp/backups/" + str(backup_id)

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region)
        return body

    def get_backup_status_by_group_id(self, region: str, tenant_name: str,
                                      group_uuid: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/groupapp/backups?group_id=" + str(group_uuid)

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def star_apps_migrate_task(self, region: str, tenant_name: str, backup_id: str,
                               data: dict) -> Optional[Dict[str, Any]]:
        """发起迁移命令"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/groupapp/backups/" + backup_id + "/restore"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(data))
        return body

    def get_apps_migrate_status(self, region: str, tenant_name: str, backup_id: str,
                                restore_id: str) -> Optional[Dict[str, Any]]:
        """获取迁移结果"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/groupapp/backups/" + backup_id + "/restore/" +
               restore_id)

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def copy_backup_data(self, region: str, tenant_name: str, data: dict) -> Optional[Dict[str, Any]]:
        """数据中心备份数据进行拷贝"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/groupapp/backupcopy"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(data))
        return body

    def get_service_build_versions(self, region: str, tenant_name: str,
                                   service_alias: str) -> Optional[Dict[str, Any]]:
        """获取组件的构建版本"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/build-list")

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def retire_service_build_version(self, region: str, tenant_name: str, service_alias: str, version_id: str,
                                     expected: dict) -> Optional[Dict[str, Any]]:
        """Protected record retirement. Never fall back to the legacy DELETE endpoint."""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url += "/v2/tenants/{}/services/{}/build-version/{}/retire".format(
            tenant_region.region_tenant_name, service_alias, version_id)
        self._set_headers(token)
        _, response = self._post(url, self.default_headers, region=region, body=json.dumps(expected))
        return response

    def inspect_service_build_version(self, region: str, tenant_name: str, service_alias: str, version_id: str,
                                      expected: dict) -> Optional[Dict[str, Any]]:
        """Read the exact build-version retirement state without invoking retirement."""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url += "/v2/tenants/{}/services/{}/build-version/{}/retirement-status".format(
            tenant_region.region_tenant_name, service_alias, version_id)
        self._set_headers(token)
        _, response = self._post(url, self.default_headers, region=region, body=json.dumps(expected))
        return response

    def cleanup_reference_operation(self, region: str, tenant_name: str, action: str, storage: str,
                                    data: dict) -> Optional[Dict[str, Any]]:
        """Call only the authenticated producer-coordination endpoints."""
        identity = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$')
        if action == 'discover':
            path = '/v2/cleanup/stores/discover'
        elif action in ('acquire', 'finish') and identity.fullmatch(storage) and data.get('kind') == 'producer':
            path = '/v2/cleanup/stores/{}/operations'.format(quote(storage, safe=''))
            if action == 'finish':
                operation = data.get('operation_id')
                if not isinstance(operation, str) or not identity.fullmatch(operation):
                    raise ValueError('invalid cleanup operation identity')
                path += '/{}/finish'.format(quote(operation, safe=''))
        else:
            raise ValueError('invalid cleanup coordination action')
        url, token = self.__get_region_access_info(tenant_name, region)
        self._set_headers(token)
        _, response = self._post(url + path, self.default_headers, region=region, body=json.dumps(data))
        return response

    def delete_service_build_version(self, region: str, tenant_name: str, service_alias: str, version_id: str,
                                     body: dict) -> Optional[Dict[str, Any]]:
        """删除组件的某次构建版本"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/build-version/" +
               version_id)

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region, body=json.dumps(body))
        return body

    def get_service_build_version_by_id(self, region: str, tenant_name: str, service_alias: str,
                                        version_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """查询组件的某次构建版本"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/build-version/" +
               version_id)

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def update_service_build_version_by_id(self, region: str, tenant_name: str, service_alias: str, version_id: str,
                                           data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """更新组件的某次构建版本的规划版本"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/build-version/" +
               version_id)

        self._set_headers(token)
        data = {key: value for key, value in data.items() if key != "vm_source_media"}
        res, body = self._put(url, self.default_headers, region=region, body=json.dumps(data))
        return res, body

    def get_team_services_deploy_version(self, region: str, tenant_name: str,
                                         data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """查询指定组件的部署版本"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/deployversions"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(data))
        return res, body

    def get_service_deploy_version(self, region: str, tenant_name: str,
                                   service_alias: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """查询指定组件的部署版本"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/deployversions"

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    # 获取数据中心应用异常信息

    def get_app_abnormal(self, url: str, token: str, region: str, start_stamp: Any,
                         end_stamp: Any) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url += "/v2/notificationEvent?start={0}&end={1}".format(start_stamp, end_stamp)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    # 第三方注册api注册方式添加endpoints
    def put_third_party_service_endpoints(self, region: str, tenant_name: str, service_alias: str,
                                          data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """第三方组件endpoint操作"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/endpoints"

        self._set_headers(token, resource_validation="true")
        res, body = self._put(url, self.default_headers, region=region, body=json.dumps(data))
        return res, body

    # 第三方注册api注册方式添加endpoints
    def post_third_party_service_endpoints(self, region: str, tenant_name: str, service_alias: str,
                                           data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """第三方组件endpoint操作"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/endpoints"

        self._set_headers(token, resource_validation="true")
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(data))
        return res, body

    # 第三方注册api注册方式添加endpoints
    def delete_third_party_service_endpoints(self, region: str, tenant_name: str, service_alias: str,
                                             data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """第三方组件endpoint操作"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/endpoints"

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region, body=json.dumps(data))
        return res, body

    # 第三方组件endpoint数据
    def get_third_party_service_pods(self, region: str, tenant_name: str,
                                     service_alias: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取第三方组件endpoint数据"""
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/endpoints"

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    # 获取第三方组件健康检测信息
    def get_third_party_service_health(self, region: str, tenant_name: str,
                                       service_alias: str) -> Tuple[Any, Optional[Dict[str, Any]]]:

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/3rd-party/probe"

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    # 修改第三方组件健康检测信息
    def put_third_party_service_health(self, region: str, tenant_name: str, service_alias: str,
                                       body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/3rd-party/probe"

        self._set_headers(token)
        res, body = self._put(url, self.default_headers, region=region, body=json.dumps(body))
        return res, body

    # 5.1版本组件批量操作
    def batch_operation_service(self, region: str, tenant_name: str,
                                body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/batchoperation"
        self._set_headers(token, resource_validation="true")
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(body), timeout=10)
        return res, body

    # 修改网关自定义配置项
    def upgrade_configuration(self, region: str, tenant_name: str, service_alias: str,
                              body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        body["tenant_id"] = tenant_region.region_tenant_id
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/rule-config"
        self._set_headers(token)
        res, body = self._put(url, self.default_headers, json.dumps(body), region=region)
        logger.debug('-------1111--body----->{0}'.format(body))
        return res, body

    def restore_properties(self, region: str, tenant_name: str, service_alias: str, uri: str,
                           body: dict) -> Optional[Dict[str, Any]]:
        """When the upgrade fails, restore the properties of the service"""

        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + uri

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, json.dumps(body), region=region)
        return body

    def list_scaling_records(self, region: str, tenant_name: str, service_alias: str, page: Optional[int] = None,
                             page_size: Optional[int] = None) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/xparecords"

        if page is not None and page_size is not None:
            url = url + "?page={}&page_size={}".format(page, page_size)

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def create_xpa_rule(self, region: str, tenant_name: str, service_alias: str,
                        data: dict) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/xparules"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, body=json.dumps(data), region=region)
        return body

    def update_xpa_rule(self, region: str, tenant_name: str, service_alias: str,
                        data: dict) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias + "/xparules"

        self._set_headers(token)
        res, body = self._put(url, self.default_headers, body=json.dumps(data), region=region)
        return body

    def update_ingresses_by_certificate(self, region_name: str, tenant_name: str,
                                        body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + region.region_tenant_name + "/gateway/certificate"
        self._set_headers(token)
        res, body = self._put(url, self.default_headers, body=json.dumps(body), region=region_name)
        return res, body

    def get_region_resources(self, enterprise_id: str, **kwargs: Any) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_name = kwargs.get("region", "")
        if kwargs.get("test"):
            self.get_enterprise_api_version_v2(enterprise_id, region=region_name)
        url, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region_name)
        url = url + "/v2/cluster"
        self._set_headers(token)
        kwargs.setdefault("retries", 1)
        kwargs.setdefault("timeout", 5)
        res, body = self._get(url, self.default_headers, **kwargs)
        return res, body

    def test_region_api(self, region_data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region = RegionConfig(**region_data)
        url = region.url + "/v2/show"
        return self._get(url, self.default_headers, region=region, for_test=True, retries=1, timeout=1, region_config=region)

    def check_region_api(self, enterprise_id: str, region: str) -> Optional[Dict[str, Any]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        try:
            url = region_info.url + "/v2/show"
            _, body = self._get(url, self.default_headers, region=region_info.region_name, retries=1, timeout=1)
            return body
        except Exception as e:
            logger.exception(e)
            return None

    def list_gateways(self, enterprise_id: str, region: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/batch-gateway?eid={0}".format(enterprise_id)
        res, body = self._get(url, self.default_headers, region=region_info.region_name)
        return res, body

    def list_namespaces(self, enterprise_id: str, region: str, content: str,
                        namespace_format: str = '') -> Tuple[Any, Optional[Dict[str, Any]]]:
        from urllib.parse import urlencode
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        params = {"eid": enterprise_id, "content": content}
        if namespace_format:
            params["format"] = namespace_format
        url += "/v2/cluster/namespace?" + urlencode(params)
        res, body = self._get(url, self.default_headers, region=region_info.region_name)
        return res, body

    def list_namespace_resources(self, enterprise_id: str, region: str, content: str,
                                 namespace: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/resource?eid={0}&content={1}&namespace={2}".format(enterprise_id, content, namespace)
        res, body = self._get(url, self.default_headers, region=region_info.region_name)
        return res, body

    def list_convert_resource(self, enterprise_id: str, region: str, namespace: str,
                              content: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/convert-resource?eid={0}&content={1}&namespace={2}".format(enterprise_id, content, namespace)
        res, body = self._get(url, self.default_headers, region=region_info.region_name, timeout=30)
        return res, body

    def resource_import(self, enterprise_id: str, region: str, namespace: str,
                        content: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/convert-resource?eid={0}&content={1}&namespace={2}".format(enterprise_id, content, namespace)
        res, body = self._post(url, self.default_headers, body="", region=region_info.region_name, timeout=30)
        return res, body

    def yaml_resource_name(self, enterprise_id: str, region: str,
                           data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/yaml_resource_name?eid={0}".format(enterprise_id)
        res, body = self._get(url, self.default_headers, body=json.dumps(data), region=region_info.region_name, timeout=20)
        return res, body

    def yaml_resource_detailed(self, enterprise_id: str, region: str,
                               data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/yaml_resource_detailed?eid={0}".format(enterprise_id)
        res, body = self._get(url, self.default_headers, body=json.dumps(data), region=region_info.region_name, timeout=20)
        return res, body

    def yaml_resource_import(self, enterprise_id: str, region: str,
                             data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/yaml_resource_import?eid={0}".format(enterprise_id)
        res, body = self._post(url, self.default_headers, body=json.dumps(data), region=region_info.region_name, timeout=300)
        return res, body

    def add_resource(self, enterprise_id: str, region: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/convert-resource?eid={0}".format(enterprise_id)
        res, body = self._post(url, self.default_headers, body=json.dumps(data), region=region_info.region_name, timeout=30)
        return res, body

    def list_tenants(self, enterprise_id: str, region: str,
                     tenant_ids: str = "") -> Tuple[Any, Optional[Dict[str, Any]]]:
        """list tenants"""
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/tenants?tenant_ids={}".format(tenant_ids)
        try:
            res, body = self._get(url, self.default_headers, region=region_info.region_name)
            return res, body
        except RegionApiBaseHttpClient.CallApiError as e:
            message = get_exception_message(e)
            return {'status': message['httpcode']}, message['body']

    def set_tenant_resource_limit(self, enterprise_id: str, tenant_name: str, region: str,
                                  body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/tenants/{0}/limit_resource".format(tenant_name)
        res, body = self._post(url, self.default_headers, region=region_info.region_name, body=json.dumps(body))
        return res, body

    def create_service_monitor(self, enterprise_id: str, region: str, tenant_name: str, service_alias: str,
                               body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/tenants/{0}/services/{1}/service-monitors".format(tenant_name, service_alias)
        res, body = self._post(url, self.default_headers, region=region_info.region_name, body=json.dumps(body))
        return res, body

    def update_service_monitor(self, enterprise_id: str, region: str, tenant_name: str, service_alias: str, name: str,
                               body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/tenants/{0}/services/{1}/service-monitors/{2}".format(tenant_name, service_alias, name)
        res, body = self._put(url, self.default_headers, region=region_info.region_name, body=json.dumps(body))
        return res, body

    def delete_service_monitor(self, enterprise_id: str, region: str, tenant_name: str, service_alias: str, name: str,
                               body: dict) -> None:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/tenants/{0}/services/{1}/service-monitors/{2}".format(tenant_name, service_alias, name)
        res, body = self._delete(url, self.default_headers, region=region_info.region_name, body=json.dumps(body))

    def delete_maven_setting(self, enterprise_id: str, region: str,
                             name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/builder/mavensetting/{0}".format(name)
        res, body = self._delete(url, self.default_headers, region=region_info.region_name)
        return res, body

    def add_maven_setting(self, enterprise_id: str, region: str,
                          body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/builder/mavensetting"
        res, body = self._post(url, self.default_headers, region=region_info.region_name, body=json.dumps(body))
        return res, body

    def get_maven_setting(self, enterprise_id: str, region: str,
                          name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/builder/mavensetting/{0}".format(name)
        res, body = self._get(url, self.default_headers, region=region_info.region_name)
        return res, body

    def update_maven_setting(self, enterprise_id: str, region: str, name: str,
                             body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/builder/mavensetting/{0}".format(name)
        res, body = self._put(url, self.default_headers, region=region_info.region_name, body=json.dumps(body))
        return res, body

    def list_maven_settings(self, enterprise_id: str, region: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/builder/mavensetting"
        res, body = self._get(url, self.default_headers, region=region_info.region_name)
        return res, body

    def update_app_ports(self, region_name: str, tenant_name: str, app_id: str,
                         data: dict) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/apps/" + app_id + "/ports"

        self._set_headers(token)
        res, body = self._put(url, self.default_headers, body=json.dumps(data), region=region_name)
        return body

    def get_app_status(self, region_name: str, tenant_name: str, region_app_id: str) -> Optional[AppStatus]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/apps/" + region_app_id + "/status"

        self._set_headers(token)
        res, body = self._put(url, self.default_headers, region=region_name)
        return body["bean"]

    def get_app_detect_process(self, region_name: str, tenant_name: str, region_app_id: str) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/apps/" + region_app_id + "/detect-process"

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return body["list"]

    def get_pod(self, region_name: str, tenant_name: str, pod_name: str) -> Optional[PodDetail]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/pods/" + pod_name

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return body["bean"]

    def install_app(self, region_name: str, tenant_name: str, region_app_id: str, data: dict) -> None:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/apps/" + region_app_id + "/install"

        self._set_headers(token)
        _, _ = self._post(url, self.default_headers, region=region_name, body=json.dumps(data))

    def list_app_services(self, region_name: str, tenant_name: str, region_app_id: str) -> Optional[List[TenantServices]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/apps/" + region_app_id + "/services"

        self._set_headers(token)
        _, body = self._get(url, self.default_headers, region=region_name)
        return body["list"]

    def create_application(self, region_name: str, tenant_name: str, body: dict) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/apps"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region_name, body=json.dumps(body))
        return body.get("bean", None)

    def batch_create_application(self, region_name: str, tenant_name: str, body: dict) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/batch_create_apps"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region_name, body=json.dumps(body))
        return body.get("list", None)

    def update_service_app_id(self, region_name: str, tenant_name: str, service_alias: str, body: dict) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias

        self._set_headers(token)
        res, body = self._put(url, self.default_headers, region=region_name, body=json.dumps(body))
        return body.get("bean", None)

    def batch_update_service_app_id(self, region_name: str, tenant_name: str, app_id: str, body: dict) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/apps/" + app_id + "/services"

        self._set_headers(token)
        res, body = self._put(url, self.default_headers, region=region_name, body=json.dumps(body))
        return body.get("bean", None)

    def update_app(self, region_name: str, tenant_name: str, app_id: str, body: dict) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/apps/" + app_id

        self._set_headers(token)
        res, body = self._put(url, self.default_headers, region=region_name, body=json.dumps(body))
        return body.get("bean", None)

    def create_app_config_group(self, region_name: str, tenant_name: str, app_id: str, body: dict) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/apps/" + app_id + "/configgroups"

        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region_name, body=json.dumps(body))
        return body.get("bean", None)

    def update_app_config_group(self, region_name: str, tenant_name: str, app_id: str, config_group_name: str,
                                body: dict) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/apps/" + app_id + "/configgroups/" + config_group_name

        self._set_headers(token)
        res, body = self._put(url, self.default_headers, region=region_name, body=json.dumps(body))
        return body.get("bean", None)

    def delete_app(self, region_name: str, tenant_name: str, app_id: str, data: dict = {}) -> None:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/apps/" + app_id

        self._set_headers(token)
        _, _ = self._delete(url, self.default_headers, region=region_name, body=json.dumps(data))

    def delete_registry_image_manifest(self, region_name: str, tenant_name: str,
                                       image_url: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/image/manifest"

        self._set_headers(token)
        return self._delete(url, self.default_headers, region=region_name, body=json.dumps({"image": image_url}))

    def delete_compose_app_by_k8s_app(self, region_name: str, tenant_name: str, k8s_app: str) -> None:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/k8s-app/" + k8s_app

        self._set_headers(token)
        _, _ = self._delete(url, self.default_headers, region=region_name)

    def delete_app_config_group(self, region_name: str, tenant_name: str, app_id: str,
                                config_group_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/apps/" + app_id + "/configgroups/" + config_group_name

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region_name)
        return res, body

    def batch_delete_app_config_group(self, region_name: str, tenant_name: str, app_id: str,
                                      config_group_names: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/{0}/apps/{1}/configgroups/{2}/batch".format(tenant_region.region_tenant_name, app_id,
                                                                             config_group_names)

        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region_name)
        return res, body

    def check_app_governance_mode(self, region_name: str, tenant_name: str, region_app_id: str, query: str) -> None:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/apps/{}/governance/check?governance_mode={}".format(tenant_region.region_tenant_name,
                                                                                        region_app_id, query)

        self._set_headers(token)
        _, _ = self._get(url, self.default_headers, region=region_name)

    def list_governance_mode(self, region_name: str, tenant_name: str) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/cluster/governance-mode"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return body.get("list", None)

    def create_governance_mode_cr(self, region_name: str, tenant_name: str, app_id: str, body: dict) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{tenant_name}/apps/{app_id}/governance-cr".format(tenant_name=tenant_name, app_id=app_id)
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region_name, body=json.dumps(body))
        return body.get("bean", None)

    def update_governance_mode_cr(self, region_name: str, tenant_name: str, app_id: str, body: dict) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{tenant_name}/apps/{app_id}/governance-cr".format(tenant_name=tenant_name, app_id=app_id)
        self._set_headers(token)
        res, body = self._put(url, self.default_headers, region=region_name, body=json.dumps(body))
        return body.get("bean", None)

    def delete_governance_mode_cr(self, region_name: str, tenant_name: str, app_id: str) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{tenant_name}/apps/{app_id}/governance-cr".format(tenant_name=tenant_name, app_id=app_id)
        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region_name)
        return body.get("bean", None)

    def get_monitor_metrics(self, region_name: str, tenant: Tenants, target: str, app_id: str,
                            component_id: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant.tenant_name, region_name)
        url = url + "/v2/monitor/metrics?target={target}&tenant={tenant_id}&app={app_id}&component={component_id}".format(
            target=target, tenant_id=tenant.tenant_id, app_id=app_id, component_id=component_id)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return body

    def check_resource_name(self, tenant_name: str, region_name: str, rtype: str, name: str) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/checkResourceName"

        self._set_headers(token)
        _, body = self._post(
            url, self.default_headers, region=region_name, body=json.dumps({
                "type": rtype,
                "name": name,
            }))
        return body["bean"]

    def parse_app_services(self, region_name: str, tenant_name: str, app_id: str, values: Any) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/apps/" + app_id + "/parse-services"

        self._set_headers(token)
        _, body = self._post(
            url, self.default_headers, region=region_name, body=json.dumps({
                "values": values,
            }))
        return body["list"]

    def list_app_releases(self, region_name: str, tenant_name: str, app_id: str) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/apps/" + app_id + "/releases"

        self._set_headers(token)
        _, body = self._get(url, self.default_headers, region=region_name)
        return body["list"]

    def sync_components(self, tenant_name: str, region_name: str, app_id: str, components: Any) -> None:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{tenant_name}/apps/{app_id}/components".format(tenant_name=tenant_name, app_id=app_id)
        self._set_headers(token)
        self._post(url, self.default_headers, body=json.dumps(components), region=region_name)

    def sync_config_groups(self, tenant_name: str, region_name: str, app_id: str, body: dict) -> None:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{tenant_name}/apps/{app_id}/app-config-groups".format(tenant_name=tenant_name, app_id=app_id)
        self._set_headers(token)
        self._post(url, self.default_headers, body=json.dumps(body), region=region_name)

    def sync_plugins(self, tenant_name: str, region_name: str, body: Any) -> None:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{tenant_name}/plugins".format(tenant_name=tenant_name)
        self._set_headers(token)
        self._post(url, self.default_headers, body=json.dumps(body), region=region_name)

    def build_plugins(self, tenant_name: str, region_name: str, body: Any) -> None:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{tenant_name}/batch-build-plugins".format(tenant_name=tenant_name)
        self._set_headers(token)
        self._post(url, self.default_headers, body=json.dumps(body), region=region_name)

    def get_region_license(self, region: RegionConfig) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url = region.url + "/license"
        self._set_headers(region.token, resource_validation="true")
        res, body = self._get(url, self.default_headers, region=region.region_name, timeout=10, check_status=False)
        content = self._jsondecode(body)
        return res, content

    def get_region_license_feature(self, tenant: Tenants, region_name: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant.tenant_name, region_name)
        url = url + "/license/features"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return body

    def get_license_cluster_id(self, enterprise_id: str, region_name: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region_name)
        url = url + "/v2/license/cluster-id"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name, timeout=10)
        return body

    def activate_license(self, enterprise_id: str, region_name: str,
                         license_code: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region_name)
        url = url + "/v2/license/activate"
        self._set_headers(token)
        res, body = self._post(
            url,
            self.default_headers,
            body=json.dumps({"license_code": license_code, "enterprise_id": enterprise_id}),
            region=region_name,
            timeout=10)
        return body

    def get_license_status(self, enterprise_id: str, region_name: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region_name)
        url = url + "/v2/license/status"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name, timeout=10)
        return body

    def list_app_statuses_by_app_ids(self, tenant_name: str, region_name: str, body: dict) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{tenant_name}/appstatuses".format(tenant_name=tenant_name)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, body=json.dumps(body), region=region_name)
        return body

    def get_component_log(self, tenant_name: str, region_name: str, service_alias: str, pod_name: str,
                          container_name: str, follow: bool = False) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        follow = "true" if follow else "false"
        url = url + "/v2/tenants/{}/services/{}/log?podName={}&containerName={}&follow={}".format(
            tenant_name, service_alias, pod_name, container_name, follow)
        self._set_headers(token)
        resp, _ = self._get(url, self.default_headers, region=region_name, preload_content=False)
        return resp

    def change_application_volumes(self, tenant_name: str, region_name: str, region_app_id: str) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/apps/{}/volumes".format(tenant_name, region_app_id)
        self._set_headers(token)
        resp, _ = self._put(url, self.default_headers, region=region_name)
        return resp

    def get_region_alerts(self, region_name: str, **kwargs: Any) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(None, region_name)
        url = url + "/api/v1/alerts"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name, timeout=10, retries=1)
        return res, body

    def create_registry_auth(self, tenant_name: str, region_name: str, body: dict) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/registry/auth".format(tenant_name)
        self._set_headers(token)
        resp, _ = self._post(url, self.default_headers, region=region_name, body=json.dumps(body))
        return resp

    def update_registry_auth(self, tenant_name: str, region_name: str, body: dict) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/registry/auth".format(tenant_name)
        self._set_headers(token)
        resp, _ = self._put(url, self.default_headers, region=region_name, body=json.dumps(body))
        return resp

    def delete_registry_auth(self, tenant_name: str, region_name: str, body: dict) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/registry/auth".format(tenant_name)
        self._set_headers(token)
        resp, _ = self._delete(url, self.default_headers, region=region_name, body=json.dumps(body))
        return resp

    def get_component_authorization_policy(self, tenant_name: str, region_name: str, service_alias: str,
                                           namespace: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/services/{}/component_authorization_policy?namespace={}&".format(
            tenant_name, service_alias, namespace)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return body

    def get_app_resource(self, enterprise_id: str, region: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/k8s-resource"
        res, body = self._get(url, self.default_headers, body=json.dumps(data), region=region_info.region_name, timeout=10)
        return res, body

    def create_app_resource(self, enterprise_id: str, region: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/k8s-resource?eid={0}".format(enterprise_id)
        res, body = self._post(url, self.default_headers, body=json.dumps(data), region=region_info.region_name, timeout=10)
        return res, body

    def update_app_resource(self, enterprise_id: str, region: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/k8s-resource"
        res, body = self._put(url, self.default_headers, body=json.dumps(data), region=region_info.region_name, timeout=10)
        return res, body

    def delete_app_resource(self, enterprise_id: str, region: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/k8s-resource"
        res, body = self._delete(
            url, self.default_headers, body=json.dumps(data), region=region_info.region_name, timeout=90)
        return res, body

    def preview_delete_app_resources(self, enterprise_id: str, region: str,
                                     data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/k8s-resource-deletions/preview"
        res, body = self._post(
            url, self.default_headers, body=json.dumps(data), region=region_info.region_name, timeout=30)
        return res, body

    def batch_delete_app_resources(self, enterprise_id: str, region: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/batch-k8s-resource"
        res, body = self._delete(
            url, self.default_headers, body=json.dumps(data), region=region_info.region_name, timeout=90)
        return res, body

    def reconcile_app_resources(self, enterprise_id: str, region: str,
                                data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/k8s-resource-reconciliations"
        res, body = self._post(
            url, self.default_headers, body=json.dumps(data), region=region_info.region_name, timeout=30)
        return res, body

    def sync_k8s_resources(self, tenant_name: str, region_name: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/cluster/sync-k8s-resources"
        res, body = self._post(url, self.default_headers, body=json.dumps(data), region=region_name, timeout=100)
        return res, body

    def get_component_k8s_attribute(self, tenant_name: str, region_name: str, service_alias: str,
                                    body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/services/{}/k8s-attributes".format(tenant_name, service_alias)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, body=json.dumps(body), region=region_name)
        return res, body

    def create_component_k8s_attribute(self, tenant_name: str, region_name: str, service_alias: str,
                                       body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/services/{}/k8s-attributes".format(tenant_name, service_alias)
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, body=json.dumps(body), region=region_name)
        return res, body

    def update_component_k8s_attribute(self, tenant_name: str, region_name: str, service_alias: str,
                                       body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/services/{}/k8s-attributes".format(tenant_name, service_alias)
        self._set_headers(token)
        res, body = self._put(url, self.default_headers, body=json.dumps(body), region=region_name)
        return res, body

    def delete_component_k8s_attribute(self, tenant_name: str, region_name: str, service_alias: str,
                                       body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/services/{}/k8s-attributes".format(tenant_name, service_alias)
        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, body=json.dumps(body), region=region_name)
        return res, body

    def get_rbd_pods(self, region: str) -> Optional[Dict[str, Any]]:
        """获取rbd pod信息"""
        region_info = self.get_region_info(region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/cluster/rbd-resource/pods"
        res, body = self._get(url, self.default_headers, None, region=region, timeout=15)
        return body

    def get_rbd_pod_log(self, region: str, pod_name: str, follow: bool = False) -> Any:
        """获取rbd logs信息"""
        region_info = self.get_region_info(region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        follow = "true" if follow else "false"
        url = url + "/v2/cluster/rbd-resource/log?pod_name={}&follow={}".format(pod_name, follow)
        res, _ = self._get(url, self.default_headers, None, region=region, preload_content=False)
        return res

    def get_rbd_component_logs(self, region: str, rbd_name: str, rows: int) -> Optional[Dict[str, Any]]:
        """获取rbd组件日志"""
        region_info = self.get_region_info(region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/cluster/rbd-name/{0}/logs?rows={1}".format(rbd_name, rows)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def get_rbd_log_files(self, region: str, rbb_name: str) -> Optional[Dict[str, Any]]:
        """获取rbd日志文件列表"""
        region_info = self.get_region_info(region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/cluster/log-file?rbd_name={}".format(rbb_name)
        res, body = self._get(url, self.default_headers, region=region)
        return body

    def create_shell_pod(self, region: str) -> Optional[Dict[str, Any]]:
        region_info = self.get_region_info(region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/cluster/shell-pod"
        data = {"region_name": region}
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(data))
        return body

    def delete_shell_pod(self, region: str, pod_name: str) -> Optional[Dict[str, Any]]:
        region_info = self.get_region_info(region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/cluster/shell-pod"
        data = {"region_name": region, "pod_name": pod_name}
        res, body = self._delete(url, self.default_headers, region=region, body=json.dumps(data))
        return body

    def get_cluster_nodes(self, region: str, timeout: Optional[int] = None, retries: Optional[int] = None,
                          connect_timeout: Optional[int] = None,
                          include_stats: bool = True) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_region_info(region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/cluster/nodes"
        if not include_stats:
            url += "?include_stats=false"
        self._set_headers(region_info.token)
        kwargs: Dict[str, Any] = {"region": region}
        if timeout is not None:
            kwargs["timeout"] = timeout
        if retries is not None:
            kwargs["retries"] = retries
        if connect_timeout is not None:
            kwargs["connect_timeout"] = connect_timeout
        res, body = self._get(url, self.default_headers, **kwargs)
        return res, body

    def get_cluster_nodes_arch(self, region: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_region_info(region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/cluster/nodes/arch"
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def get_vm_capabilities(self, region: str, tenant_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        url = url + "/v2/tenants/" + tenant_region.region_tenant_name + "/vm/capabilities"

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def create_vm_snapshot(self, region: str, tenant_name: str, service_alias: str,
                           body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        allowed = {"name", "description", "request_id", "manifest_id", "power_after", "operator"}
        if not isinstance(body, dict) or set(body) - allowed or any(not isinstance(value, str) for value in body.values()):
            raise ServiceHandleException("invalid VM snapshot create body", status_code=400)
        self._validated_vm_snapshot_name(body.get("name", ""))
        for key in ("request_id", "manifest_id"):
            if key in body:
                self._validated_vm_snapshot_request_id(body[key])
        url, headers = self._vm_snapshot_access(region, tenant_name, service_alias)
        return self._vm_snapshot_request(region, url, headers, "POST", body)

    def _vm_snapshot_request(self,
                             region: str,
                             url: str,
                             headers: Dict[str, Any],
                             method: str,
                             body: Optional[dict] = None,
                             connect_timeout: int = 5) -> Tuple[Any, Optional[Dict[str, Any]]]:
        # A worker needs the actual HTTP status and full error/identity bean.
        # Generic _check_status may collapse these into a message-only error.
        options: Dict[str, Any] = dict(region=region, timeout=15, connect_timeout=connect_timeout, retries=0)
        if body is not None:
            options["body"] = json.dumps(body)
        status, raw = self._request(url, method, headers=headers, **options)
        value = self._jsondecode(raw) if raw else None
        return AttributeDict({"status": status}), AttributeDict(value) if isinstance(value, dict) else value

    @staticmethod
    def _validated_vm_snapshot_request_id(request_id: str) -> str:
        if not isinstance(request_id, str) or re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", request_id) is None:
            raise ServiceHandleException("invalid VM snapshot request id", status_code=400)
        return request_id

    def command_vm_snapshot(self, region: str, tenant_name: str, service_alias: str, snapshot_name: str, action: str,
                            body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        self._validated_vm_snapshot_name(snapshot_name)
        allowed = {
            "operation_id", "core_hash", "request_id", "snapshot_uid", "content_uid", "native_proof_hash", "manifest_id",
            "manifest_document_hash", "ack_kind"
        }
        if action not in {"halt", "create", "resume", "finalize", "cancel", "delete"} or not isinstance(body, dict):
            raise ServiceHandleException("invalid VM snapshot action", status_code=400)
        if set(body) - allowed or not {"operation_id", "core_hash", "request_id"} <= set(body):
            raise ServiceHandleException("invalid VM snapshot action body", status_code=400)
        if any(not isinstance(value, str) or len(value) > 4096 for value in body.values()):
            raise ServiceHandleException("invalid VM snapshot action value", status_code=400)
        self._validated_vm_snapshot_request_id(body["operation_id"])
        self._validated_vm_snapshot_request_id(body["request_id"])
        if re.fullmatch(r"[a-f0-9]{64}", body["core_hash"]) is None or len(json.dumps(body).encode("utf-8")) > 16 << 10:
            raise ServiceHandleException("invalid VM snapshot action seal", status_code=400)
        url, headers = self._vm_snapshot_access(region, tenant_name, service_alias, snapshot_name)
        if action == "delete":
            return self._vm_snapshot_request(region, url, headers, "DELETE", body)
        return self._vm_snapshot_request(region, url + "/" + action, headers, "POST", body)

    def _vm_restore_rpc(self,
                        region: str,
                        tenant_name: str,
                        service_alias: str,
                        suffix: str,
                        method: str = 'GET',
                        body: Optional[str] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        url, headers = self._vm_snapshot_access(region, tenant_name, service_alias)
        url = url[:-len('/vm-snapshots')] + suffix
        # Keep the raw HTTP/error envelope: the common 409 handler drops bean,
        # and an accepted unknown outcome is not an exception or completion.
        status, content = self._request(url,
                                        method,
                                        headers=headers,
                                        body=body,
                                        region=region,
                                        connect_timeout=3,
                                        timeout=5,
                                        retries=0)
        try:
            if not content or len(content) > 1048576:
                raise ValueError()
            value = json.loads(content)
            if not isinstance(value, dict):
                raise ValueError()
        except (ValueError, TypeError, UnicodeError):
            raise ServiceHandleException('vm_restore_read_failed', '读取恢复状态失败', status_code=502) from None
        return {'status': status}, value

    def get_vm_restore_control(self, region: str, tenant_name: str,
                               service_alias: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        return self._vm_restore_rpc(region, tenant_name, service_alias, '/vm-restore-control')

    def get_vm_restore(self, region: str, tenant_name: str, service_alias: str,
                       operation_id: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        from console.utils.vm_restore_rpc import operation_id as validate_operation_id
        validate_operation_id(operation_id)
        return self._vm_restore_rpc(region, tenant_name, service_alias, '/vm-restores/' + operation_id)

    def command_vm_restore(self, region: str, tenant_name: str, service_alias: str, operation_id: str, action: str,
                           body: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        from console.utils.vm_restore_rpc import command_body, operation_id as validate_operation_id
        validate_operation_id(operation_id)
        encoded = command_body(action, body)
        return self._vm_restore_rpc(region, tenant_name, service_alias, '/vm-restores/{}/steps/{}'.format(operation_id, action),
                                    'POST', encoded)

    @staticmethod
    def _validated_vm_snapshot_name(snapshot_name: str) -> str:
        # Match Region's DNS1123 subdomain contract before constructing a URL.
        # URL quoting leaves dot segments unchanged; transport normalizes them.
        pattern = r"[a-z0-9](?:[-a-z0-9]*[a-z0-9])?(?:\.[a-z0-9](?:[-a-z0-9]*[a-z0-9])?)*"
        if not isinstance(snapshot_name, str) or len(snapshot_name) > 253 or re.fullmatch(pattern, snapshot_name) is None:
            raise ServiceHandleException("invalid VM snapshot name", status_code=400)
        return snapshot_name

    def _vm_snapshot_access(self,
                            region: str,
                            tenant_name: str,
                            service_alias: str,
                            snapshot_name: Optional[str] = None) -> Tuple[str, Dict[str, Any]]:
        if not isinstance(service_alias, str) or service_alias in ("", ".", ".."):
            raise ServiceHandleException("invalid VM snapshot service path", status_code=400)
        url, token = self.__get_region_access_info(tenant_name, region)
        tenant_region = self.__get_tenant_region_info(tenant_name, region)
        if not isinstance(tenant_region.region_tenant_name, str) or tenant_region.region_tenant_name in ("", ".", ".."):
            raise ServiceHandleException("invalid VM snapshot tenant path", status_code=400)
        url += "/v2/tenants/{}/services/{}/vm-snapshots".format(quote(tenant_region.region_tenant_name, safe=""),
                                                                quote(service_alias, safe=""))
        if snapshot_name is not None:
            url += "/" + quote(snapshot_name, safe="")
        # Each request owns its authentication headers; other region calls must
        # not change the authority of a pending snapshot operation.
        headers: Dict[str, Any] = {"Connection": "keep-alive", "Content-Type": "application/json"}
        if settings.MODULES["RegionToken"]:
            headers["Authorization"] = token or os.environ.get("REGION_TOKEN", "")
        return url, headers

    def get_vm_snapshot_capability(self, region: str, tenant_name: str,
                                   service_alias: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, headers = self._vm_snapshot_access(region, tenant_name, service_alias)
        url = url[:-len('/vm-snapshots')] + '/vm-snapshot-capability'
        return self._vm_snapshot_request(region, url, headers, "GET", connect_timeout=3)

    def list_vm_snapshots(self,
                          region: str,
                          tenant_name: str,
                          service_alias: str,
                          page: int = 1,
                          page_size: int = 20) -> Tuple[Any, Optional[Dict[str, Any]]]:
        if type(page) is not int or type(page_size) is not int or page < 1 or not 1 <= page_size <= 100:
            raise ServiceHandleException("invalid VM snapshot pagination", status_code=400)
        url, headers = self._vm_snapshot_access(region, tenant_name, service_alias)
        url += "?" + urlencode({"page": page, "page_size": page_size})
        return self._vm_snapshot_request(region, url, headers, "GET")

    def get_vm_snapshot(self, region: str, tenant_name: str, service_alias: str,
                        snapshot_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        snapshot_name = self._validated_vm_snapshot_name(snapshot_name)
        url, headers = self._vm_snapshot_access(region, tenant_name, service_alias, snapshot_name)
        return self._vm_snapshot_request(region, url, headers, "GET")

    def start_native_vm_restore(self, region: str, tenant_name: str, service_alias: str, snapshot_name: str,
                                request_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        snapshot_name = self._validated_vm_snapshot_name(snapshot_name)
        request_id = self._validated_vm_snapshot_request_id(request_id)
        url, headers = self._vm_snapshot_access(region, tenant_name, service_alias, snapshot_name)
        return self._vm_snapshot_request(region, url + "/restore", headers, "POST", {"request_id": request_id})

    def get_native_vm_restore(self, region: str, tenant_name: str, service_alias: str, snapshot_name: str,
                              request_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        snapshot_name = self._validated_vm_snapshot_name(snapshot_name)
        request_id = self._validated_vm_snapshot_request_id(request_id)
        url, headers = self._vm_snapshot_access(region, tenant_name, service_alias, snapshot_name)
        return self._vm_snapshot_request(region, url + "/restore/" + request_id, headers, "GET")

    def prepare_vm_snapshot(self, region: str, tenant_name: str, service_alias: str,
                            body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """Return Region acceptance unchanged; the durable worker drives steps."""
        url, headers = self._vm_snapshot_access(region, tenant_name, service_alias)
        return self._post(url, headers, region=region, body=json.dumps(body), timeout=15, connect_timeout=5, retries=0)

    def vm_snapshot_action(self, region: str, tenant_name: str, service_alias: str, snapshot_name: str, action: str,
                           body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        if action not in ("halt", "create", "resume", "finalize", "cancel", "delete"):
            raise ServiceHandleException("invalid VM snapshot action", status_code=400)
        snapshot_name = self._validated_vm_snapshot_name(snapshot_name)
        url, headers = self._vm_snapshot_access(region, tenant_name, service_alias, snapshot_name)
        url += "/" + action
        return self._post(url, headers, region=region, body=json.dumps(body), timeout=15, connect_timeout=5, retries=0)

    def delete_vm_snapshot(self, region: str, tenant_name: str, service_alias: str, snapshot_name: str,
                           body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        snapshot_name = self._validated_vm_snapshot_name(snapshot_name)
        url, headers = self._vm_snapshot_access(region, tenant_name, service_alias, snapshot_name)
        return self._delete(url, headers, region=region, body=json.dumps(body), timeout=15, connect_timeout=5, retries=0)

    def get_node_info(self, region: str, node_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_region_info(region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/cluster/nodes/{0}/detail".format(node_name)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def operate_node_action(self, region: str, node_name: str, action: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_region_info(region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/cluster/nodes/{0}/action/{1}".format(node_name, action)
        res, body = self._post(url, self.default_headers, region=region)
        return res, body

    def get_node_labels(self, region: str, node_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_region_info(region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/cluster/nodes/{0}/labels".format(node_name)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def update_node_labels(self, region: str, node_name: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_region_info(region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/cluster/nodes/{0}/labels".format(node_name)
        res, body = self._put(url, self.default_headers, region=region, body=json.dumps(data))
        return res, body

    def get_node_taints(self, region: str, node_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_region_info(region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/cluster/nodes/{0}/taints".format(node_name)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def update_node_taints(self, region: str, node_name: str, data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_region_info(region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/cluster/nodes/{0}/taints".format(node_name)
        res, body = self._put(url, self.default_headers, region=region, body=json.dumps(data))
        return res, body

    def get_rainbond_components(self, region: str, timeout: Optional[int] = None, retries: Optional[int] = None,
                                connect_timeout: Optional[int] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_region_info(region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/cluster/rbd-components"
        self._set_headers(region_info.token)
        kwargs: Dict[str, Any] = {"region": region}
        if timeout is not None:
            kwargs["timeout"] = timeout
        if retries is not None:
            kwargs["retries"] = retries
        if connect_timeout is not None:
            kwargs["connect_timeout"] = connect_timeout
        res, body = self._get(url, self.default_headers, **kwargs)
        return res, body

    def get_container_disk(self, region: str, container_type: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_region_info(region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = url + "/v2/container_disk/{}".format(container_type)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def list_plugins(self, enterprise_id: str, region_name: str, official: Any, timeout: int = 10, retries: int = 2,
                     connect_timeout: Optional[int] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url + "/v2/cluster/plugins?official={0}".format(official)
        self._set_headers(region_info.token)
        kwargs = {"region": region_name, "timeout": timeout, "retries": retries}
        if connect_timeout is not None:
            kwargs["connect_timeout"] = connect_timeout
        res, body = self._get(url, self.default_headers, **kwargs)
        return res, body

    def cluster_plugin_exists(self, enterprise_id: str, region_name: str, plugin_name: str) -> bool:
        """Lightweight probe for whether an official plugin exists in a cluster.

        Uses short timeouts and no retries so an unreachable cluster fails fast
        instead of stacking the default connect/read timeouts. Raises on
        transport errors or a missing endpoint (404 on older regions); callers
        decide how to react.
        """
        region_info = self.get_enterprise_region_info(enterprise_id, region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url + "/v2/cluster/plugins/exists?name={0}".format(plugin_name)
        _, body = self._get(
            url, self.default_headers, region=region_name, timeout=3, connect_timeout=2, retries=0)
        bean = (body or {}).get("bean") or {}
        return bool(bean.get("exist"))

    def create_rbdplugin(self, enterprise_id: str, region_name: str, plugin_data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url + "/v2/cluster/plugins"
        res, body = self._post(url, self.default_headers, json.dumps(plugin_data), region=region_name, timeout=10)
        return res, body

    def sync_security_center_network_policy_dependencies(self, tenant_name: str, region_name: str, query: Dict[str, Any],
                                                         data: Dict[str, Any]) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += (
            "/v2/platform/backend/plugins/rainbond-security-center/api/v1/"
            "security-reports/component/network-policy/sync-dependencies"
        )
        params = {key: value for key, value in query.items() if value is not None}
        if params:
            url += "?" + urlencode(params)
        self._set_headers(region_info.token)
        res, body = self._post(
            url,
            self.default_headers,
            json.dumps(data),
            region=region_name,
            timeout=5,
            connect_timeout=2,
            retries=0,
        )
        return res, body

    def list_abilities(self, enterprise_id: str, region_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url + "/v2/cluster/abilities"
        res, body = self._get(url, self.default_headers, region=region_name, timeout=10)
        return res, body

    def update_ability(self, enterprise_id: str, region_name: str, ability_id: str,
                       body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url + "/v2/cluster/abilities/{ability_id}".format(ability_id=ability_id)
        res, body = self._put(url, self.default_headers, body=json.dumps(body), region=region_name, timeout=10)
        return res, body

    def get_ability(self, enterprise_id: str, region_name: str, ability_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url + "/v2/cluster/abilities/{ability_id}".format(ability_id=ability_id)
        res, body = self._get(url, self.default_headers, region=region_name, timeout=10)
        return res, body

    def get_cnb_frameworks(self, enterprise_id: str, region: str, lang: str = "nodejs") -> Optional[Dict[str, Any]]:
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/cnb/frameworks?lang={0}".format(lang)
        res, body = self._get(url, self.default_headers, region=region_info.region_name)
        return body

    def post_proxy(self, region_name: str, path: str, data: dict) -> Optional[Dict[str, Any]]:
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url + path
        self._set_headers(region_info.token)
        res, body = self._post(url, self.default_headers, region=region_name, body=json.dumps(data))
        return body

    def get_proxy(self, region_name: str, path: str, check_status: bool = True,
                  app_id: str = "") -> Optional[Dict[str, Any]]:
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        if app_id:
            region_app_id = region_app_repo.get_region_app_id(region_name, app_id)
            path = path.replace("appID=" + str(app_id), "appID=" + region_app_id) + "&intID=" + str(app_id)
        url = region_info.url + path
        self._set_headers(region_info.token)
        res, body = self._get(url, self.default_headers, region=region_name, check_status=check_status)
        return body

    def get_files(self, region_name: str, tenant_name: str, service_alias: str, path: str, pod_name: str,
                  container_name: str, namespace: str) -> Optional[Dict[str, Any]]:
        """获取组件的构建版本"""

        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = (url + "/v2/tenants/" + tenant_region.region_tenant_name + "/services/" + service_alias +
               "/file-manage?path={0}&pod_name={1}&container_name={2}&namespace={3}".format(
                   path, pod_name, container_name, namespace))

        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name, timeout=30)
        return body

    def get_pod_volume(self, region_name: str, tenant_name: str, pod_name: str, namespace: str, volume_path: str,
                       service: Any) -> Tuple[Any, Optional[Dict[str, Any]]]:
        region_info = self.get_region_info(region_name=region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url = (
            url +
            "/v2/tenants/{0}/services/{1}/pod-volume?pod_name={2}&namespace={3}&volume_path={4}&k8s_component_name={5}".format(
                tenant_name, service.service_alias, pod_name, namespace, volume_path, service.k8s_component_name))
        res, body = self._get(url, self.default_headers, region=region_name, timeout=10)
        return res, body

    def get_app_peer_authentications(self, tenant_name: str, region_name: str, region_app_id: str, namespace: str,
                                     name: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/apps/{}/app_peer_authentications".format(tenant_region.region_tenant_name, region_app_id)
        url = url + "?namespace={0}&name={1}".format(namespace, name)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return body

    def app_peer_authentications(self, tenant_name: str, region_name: str, region_app_id: str,
                                 data: dict) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/apps/{}/app_peer_authentications".format(tenant_region.region_tenant_name, region_app_id)
        self._set_headers(token)
        res, body = self._put(url, self.default_headers, body=json.dumps(data), region=region_name)
        return body

    def get_app_authorization_policy(self, tenant_name: str, region_name: str, region_app_id: str, namespace: str,
                                     name: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/apps/{}/app_authorization_policy".format(tenant_region.region_tenant_name, region_app_id)
        url = url + "?namespace={0}&name={1}".format(namespace, name)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return body

    def app_authorization_policy(self, tenant_name: str, region_name: str, region_app_id: str,
                                 data: dict) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/apps/{}/app_authorization_policy".format(tenant_region.region_tenant_name, region_app_id)
        self._set_headers(token)
        res, body = self._put(url, self.default_headers, body=json.dumps(data), region=region_name)
        return body

    def get_app_gray_release(self, tenant_name: str, region_name: str, region_app_id: str, namespace: str,
                             component_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/apps/{}/gray_release".format(tenant_region.region_tenant_name, region_app_id)
        url = url + "?namespace={0}&app_id={1}&component_id={2}".format(namespace, region_app_id, component_id)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def create_app_gray_release(self, tenant_name: str, region_name: str, region_app_id: str, data: dict) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/apps/{}/gray_release".format(tenant_region.region_tenant_name, region_app_id)
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, body=json.dumps(data), region=region_name)
        return body.get("bean", None)

    def update_app_gray_release(self, tenant_name: str, region_name: str, region_app_id: str, data: dict) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/apps/{}/gray_release".format(tenant_region.region_tenant_name, region_app_id)
        self._set_headers(token)
        res, body = self._put(url, self.default_headers, body=json.dumps(data), region=region_name)
        return body.get("bean", None)

    def operate_app_gray_release(self, tenant_name: str, region_name: str, region_app_id: str, namespace: str,
                                 operation_method: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/apps/{}/operate_gray_release".format(tenant_region.region_tenant_name, region_app_id)
        url = url + "?namespace={0}&app_id={1}&operation_method={2}".format(namespace, region_app_id, operation_method)
        self._set_headers(token)
        res, body = self._put(url, self.default_headers, region=region_name)
        return body

    def save_yaml(self, app_id: str, body: dict) -> None:
        name = body["bean"].get("name")
        data = {
            "app_id": app_id,
            "name": name,
            "kind": body["bean"].get("kind"),
            "content": body["bean"].get("content"),
            "state": 1,
        }
        if len(k8s_resources_repo.get_route_by_name(app_id, name)) == 0:
            k8s_resources_repo.create(**data)
        else:
            k8s_resources_repo.update(app_id=app_id, name=name, kind=data["kind"], content=body["bean"]["content"])

    def api_gateway_post_proxy(self, region: RegionConfig, tenant_name: str, path: str, data: dict, app_id: str,
                               service_alias: str = "", port: Any = "") -> Any:
        if app_id:
            region_app_id = region_app_repo.get_region_app_id(region.region_name, app_id)
            if "routes/http?" in path:
                if data.get("websocket") != "" and service_alias:
                    # 处理多个service_alias，用逗号分隔
                    service_aliases = [alias.strip() for alias in service_alias.split(',') if alias.strip()]

                    for single_service_alias in service_aliases:
                        svc = service_repo.get_service_by_service_alias(single_service_alias)
                        if not svc:
                            continue

                        domains = domain_repo.get_service_domain_by_container_port(svc.service_id, int(port))
                        if domains:
                            domain_name = data.get("name")
                            if domain_name:
                                domain = domains[0]
                                if domain.domain_name in domain_name:
                                    domain_hosts = data.get("match", {}).get("hosts", [])
                                    if domain_hosts:
                                        domain.domain_name = domain_hosts[0]
                                        domain.save()

                            gateway_rule = configuration_repo.get_configuration_by_rule_id(domains[0].http_rule_id)
                            value_data = {
                                "set_headers": [
                                    {"item_key": "WebSocket", "item_value": str(data.get("websocket"))},
                                ]
                            }
                            value = json.dumps(value_data)
                            if gateway_rule:
                                gateway_rule.value = value
                                gateway_rule.save()
                            else:
                                cf_dict = dict()
                                cf_dict["rule_id"] = domains[0].http_rule_id
                                cf_dict["value"] = value
                                configuration_repo.add_configuration(**cf_dict)
            path = path.replace("appID=" + str(app_id), "appID=" + region_app_id) + "&intID=" + str(app_id)

        url = region.url + path
        self._set_headers(region.token)
        res, body = self._post(url, self.default_headers, region=region, body=json.dumps(data), region_config=region)
        return body["bean"]

    def api_gateway_get_proxy(self, region: RegionConfig, tenant_id: str, path: str, app_id: Any,
                              query: str = "") -> Optional[Dict[str, Any]]:
        # 如果指定了 app_id，则转换为区域特定的 app_id，并追加 intID 参数
        if app_id:
            region_app_id = region_app_repo.get_region_app_id(region.region_name, app_id)
            path = path.replace(f"appID={app_id}", f"appID={region_app_id}") + f"&intID={app_id}"
        # 设置请求头并发送 GET 请求
        self._set_headers(region.token)
        res, body = self._get(region.url + path, self.default_headers, region=region, region_config=region)
        # 如果路径中包含特定的路由信息，需要进一步处理返回结果
        if "routes/http?" in path:
            # 获取所有应用 ID，单个或多个
            app_ids = [app_id] if app_id else ServiceGroup.objects.filter(tenant_id=tenant_id).values_list("ID",
                                                                                                           flat=True)
            # 获取区域应用映射关系
            r_apps = region_app_repo.list_by_app_ids(region.region_name, app_ids)
            region_app_map = {r_app.region_app_id: r_app.app_id for r_app in r_apps}
            # 获取服务与组件的映射
            from console.repositories.group import group_service_relation_repo
            if app_id:
                svc_ids = group_service_relation_repo.list_serivce_ids_by_app_id(tenant_id, region.region_name, app_id)
                components = service_repo.get_services_by_service_ids(svc_ids)
            else:
                components = service_repo.get_service_by_tenant(tenant_id)
            component_dict = {f"-{cpt.service_alias}": cpt.service_cname for cpt in components}
            # 处理域名列表
            domains = []
            for domain in body.get("list", []):
                name = domain.get("name", "")
                name_split = name.split('|')
                # 跳过不符合预期的 name 格式
                if len(name_split) < 3:
                    continue
                # 解析域名和组件名
                domain_name = name_split[1].split('p-p')[0]
                component_name = component_dict.get(name_split[2], "")
                # 如果提供了 query，但 domain_name 和 component_name 都不包含 query，则跳过
                if query and (query not in domain_name and query not in component_name):
                    continue
                # 构造域名对象
                region_app_id = name_split[0]
                app_id = region_app_map.get(region_app_id)
                domain["component_name"] = component_name
                domain["original_name"] = name  # 保存原始的 name 格式（用于更新路由）
                domain["name"] = f"{app_id}{name_split[1]}{name_split[2]}"
                # 添加到结果集
                domains.append(domain)
            # 更新返回数据的域名列表
            body["list"] = domains
        return body

    def api_gateway_delete_proxy(self, region: str, tenant_name: str, path: str) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region)
        self._set_headers(token)
        res, body = self._delete(url + path, self.default_headers, region=region)
        if body.get("list", []):
            for n in body["list"]:
                # 在这里对每个元素进行操作
                k8s_resources_repo.delete_route_by_name(n)
        return body["bean"]

    def get_port(self, region: str, tenant_name: str, lock: bool = False) -> Tuple[Any, Optional[Dict[str, Any]]]:
        url, token = self.__get_region_access_info(tenant_name, region)
        url = url + "/v2/gateway/ports?lock={}".format(lock)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region)
        return res, body

    def api_gateway_bind_tcp_domain(self, region: str, tenant_name: str, k8s_service_name: str, container_port: int,
                                    app_id: str, ingressPort: Optional[int] = None, service_id: str = "",
                                    service_type: str = "", protocol: str = "tcp") -> Optional[Dict[str, Any]]:
        """
        根据endpoint 0.0.0.0:10000 来监听，将请求转发到 region 处理，需要绑定k8s的service
        """
        data = {
            "protocol": protocol,
            "match": {
                "host": "0.0.0.0",
                "ingressPort": ingressPort
            },
            "backend": {
                "serviceName": k8s_service_name,
                "servicePort": container_port
            }
        }
        region_app_id = region_app_repo.get_region_app_id(region, app_id)

        path = "/v2/proxy-pass/gateway/" + tenant_name + "/routes/tcp?appID=" + str(
            region_app_id) + "&service_id=" + service_id + "&service_type=" + service_type + "&port=" + str(container_port)
        return self.post_proxy(region, path, data)

    def api_gateway_bind_http_domain(self, service_name: str, region: RegionConfig, tenant_name: str, domains: Any,
                                     svc: Any, app_id: str) -> Any:
        """
        根据域名，k8s的service生成 http 路由规则，默认全部转发。/*
        """
        body = {
            "match": {
                "hosts": domains,
                "paths": ["/*"],
            },
            "backends": [{
                "serviceName": svc.k8s_service_name,
                "servicePort": svc.container_port,
                "weight": 100,
            }],
            "authentication": {
                "enable": False,
                "type": "basicAuth",
                "keyAuth": {}
            }
        }
        path = "/api-gateway/v1/" + tenant_name + "/routes/http?appID=" + str(
            app_id) + "&service_alias=" + service_name + "&port=" + str(svc.container_port)+"&default=true"
        return self.api_gateway_post_proxy(region, tenant_name, path, body, app_id)

    def get_api_gateway(self, region: RegionConfig, tenant: Tenants, app_id: str) -> Optional[Dict[str, Any]]:
        path = "/api-gateway/v1/" + tenant.tenant_name + "/routes/http?appID=" + str(app_id)
        return self.api_gateway_get_proxy(region, tenant.tenant_id, path, app_id)

    def api_gateway_bind_http_domain_convert(self, service_name: str, region: RegionConfig, tenant_name: str,
                                             domains: Any, svc: Any, app_id: str) -> Any:
        """
        根据域名，k8s的service生成 http 路由规则，默认全部转发。/*
        """
        body = {
            "match": {
                "hosts": domains,
                "paths": ["/*"],
            },
            "backends": [{
                "serviceName": svc.k8s_service_name,
                "servicePort": svc.container_port
            }],
            "authentication": {
                "enable": False,
                "type": "basicAuth",
                "keyAuth": {}
            }
        }
        path = "/api-gateway/v1/" + tenant_name + "/routes/http?appID=&service_alias=" + service_name
        return self.api_gateway_post_proxy(region, tenant_name, path, body, app_id)

    def delete_proxy(self, region_name: str, path: str, data: Optional[dict] = None) -> Optional[Dict[str, Any]]:
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url + path
        self._set_headers(region_info.token)
        if data:
            res, body = self._delete(url, self.default_headers, region=region_name, body=json.dumps(data))
        else:
            res, body = self._delete(url, self.default_headers, region=region_name)
        return body

    def put_proxy(self, region_name: str, path: str, data: dict) -> Optional[Dict[str, Any]]:
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url + path
        self._set_headers(region_info.token)
        res, body = self._put(url, self.default_headers, region=region_name, body=json.dumps(data))
        return body

    def sse_proxy(self, region_name: str, path: str) -> StreamingHttpResponse:
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        if path.startswith("/v2/tenants/"):
            try:
                parts = path.split("/")
                tenant_name = parts[3]
                tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
                parts[3] = tenant_region.region_tenant_name
                path = "/".join(parts)
            except Exception:
                pass
        url = region_info.url + path
        client = self.get_client(region_config=region_info)
        self._set_headers(region_info.token)
        # requests
        resp = client.request(
            method="GET",
            url=url,
            headers=self.default_headers,
            preload_content=False,
            timeout=urllib3.Timeout(connect=30, read=60 * 60),
        )

        def event_stream() -> Any:
            decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
            try:
                try:
                    for chunk in resp.stream(4096):
                        text = decoder.decode(chunk)
                        if text:
                            yield text
                except (urllib3.exceptions.ProtocolError, urllib3.exceptions.ReadTimeoutError) as error:
                    logger.info("SSE upstream stream ended: %s", error)
                remaining = decoder.decode(b"", final=True)
                if remaining:
                    yield remaining
            finally:
                resp.close()

        response = StreamingHttpResponse(event_stream(), content_type='text/event-stream')
        response['Content-Encoding'] = 'identity'
        return response

    def get_component_pod_log(
            self,
            tenant_name: str,
            region_name: str,
            service_alias: str,
            pod_name: str,
            lines: int = 100,
            container_name: str = "",
            read_timeout: int = 30,
            follow: Optional[bool] = None,
            previous: bool = False) -> Any:
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/services/{}/pods/{}/logs?lines={}".format(
            tenant_region.region_tenant_name, service_alias, pod_name, lines
        )
        if container_name:
            url += "&container={}".format(container_name)
        if follow is not None:
            url += "&follow={}".format("true" if follow else "false")
        if previous:
            url += "&previous=true"
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        client = self.get_client(region_config=region_info)
        d_connect, _ = self.get_default_timeout_conifg()
        self._set_headers(token)
        resp = client.request(
            method="GET",
            url=url,
            headers=self.default_headers,
            preload_content=False,
            timeout=urllib3.Timeout(connect=d_connect, read=read_timeout),
        )
        return resp

    def exec_component_pod(self,
                           tenant_name: str,
                           region_name: str,
                           service_alias: str,
                           pod_name: str,
                           container_name: str,
                           command: Any,
                           timeout_seconds: int = 30) -> Optional[Dict[str, Any]]:
        """在指定 Pod 的容器内一次性执行命令。

        仅适用于处于 Running 状态的容器。如果目标容器没有运行（崩溃、等待中等），
        region 会返回可区分的错误，此处会转换为带有 "container not running" 标识的
        ServiceHandleException，调用方据此引导用户改用 previous 日志排查。
        """
        url, token = self.__get_region_access_info(tenant_name, region_name)
        tenant_region = self.__get_tenant_region_info(tenant_name, region_name)
        url = url + "/v2/tenants/{}/services/{}/pods/{}/exec".format(
            tenant_region.region_tenant_name, service_alias, pod_name
        )
        body = {"command": command}
        if container_name:
            body["container"] = container_name
        if timeout_seconds:
            body["timeout_seconds"] = timeout_seconds
        self._set_headers(token)
        try:
            res, body = self._post(url, self.default_headers, region=region_name, body=json.dumps(body))
            return body
        except RegionApiBaseHttpClient.CallApiError as e:
            message = e.body.get("msg") if isinstance(e.body, dict) else ""
            message = message or ""
            if self.__is_container_not_running_message(message):
                raise ServiceHandleException(
                    status_code=400,
                    msg="container not running",
                    msg_show="目标容器未处于运行状态，无法执行命令，请改用上一次（previous）容器日志排查")
            raise e

    @staticmethod
    def __is_container_not_running_message(message: str) -> bool:
        if not message:
            return False
        lowered = message.lower()
        keywords = (
            "container not running",
            "not running",
            "is waiting",
            "is terminated",
            "containercreating",
            "crashloopbackoff",
        )
        for keyword in keywords:
            if keyword in lowered:
                return True
        return False

    def upgrade_region(self, region_name: str, data: dict) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(None, region_name)
        url = url + "/v2/cluster/rbd-upgrade"
        self._set_headers(token)
        res, body = self._post(url, self.default_headers, region=region_name, body=json.dumps(data))
        return body

    def list_upgrade_status(self, region_name: str) -> Optional[Dict[str, Any]]:
        url, token = self.__get_region_access_info(None, region_name)
        url = url + "/v2/cluster/rbd-upgrade/status"
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return body

    def get_lang_version(self, enterprise_id: str, region: str, lang: str, show: Any,
                         build_strategy: str = "") -> Optional[Dict[str, Any]]:
        """
        获取语言版本信息。

        Args:
            enterprise_id (str): 企业 ID。
            region (str): 区域名称。
            lang (str): 语言名称。

        Returns:
            dict: 包含语言版本信息的字典。
        """
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/langVersion?language={0}&show={1}".format(lang, show)
        if build_strategy:
            url += "&build_strategy={0}".format(build_strategy)
        res, body = self._get(url, self.default_headers, region=region_info.region_name)
        return body

    def create_lang_version(self, enterprise_id: str, region: str, data: dict) -> Optional[Dict[str, Any]]:
        """
        创建语言版本。

        Args:
            enterprise_id (str): 企业 ID。
            region (str): 区域名称。
            data (dict): 请求体，包含要创建的语言版本信息。

        Returns:
            dict: 包含创建的语言版本信息的字典。
        """
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/langVersion"
        res, body = self._post(url, self.default_headers, body=json.dumps(data), region=region_info.region_name)
        return body

    def update_lang_version(self, enterprise_id: str, region: str, data: dict) -> Optional[Dict[str, Any]]:
        """
           更新语言版本。

           Args:
               enterprise_id (str): 企业 ID。
               region (str): 区域名称。
               data (dict): 请求体，包含要更新的语言版本信息。

           Returns:
               dict: 包含更新的语言版本信息的字典。
           """
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/langVersion"
        res, body = self._put(url, self.default_headers, body=json.dumps(data), region=region_info.region_name)
        return body

    def delete_lang_version(self, enterprise_id: str, region: str, data: dict) -> Optional[Dict[str, Any]]:
        """
        删除语言版本。

        Args:
            enterprise_id (str): 企业 ID。
            region (str): 区域名称。
            data (dict): 请求体，包含要删除的语言版本信息。

        Returns:
            dict: 包含删除的语言版本信息的字典。
        """
        region_info = self.get_enterprise_region_info(enterprise_id, region)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/langVersion"
        res, body = self._delete(url, self.default_headers, body=json.dumps(data), region=region_info.region_name)
        return body

    def set_over_score_rate(self, data: dict) -> Dict[str, Any]:
        ret_data = {}
        region_infos = RegionConfig.objects.filter()
        if not region_infos:
            raise ServiceHandleException("region not found")
        for region_info in region_infos:
            url = region_info.url
            url += "/v2/cluster/over_score"
            res, body = self._post(url, self.default_headers, body=json.dumps(data), region=region_info.region_name)
            ret_data[region_info.region_name] = body
        return ret_data

    def get_kubeblocks_supported_databases(self, region_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        获取 KubeBlocks 支持的数据库类型列表
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/kubeblocks/supported-databases"
        self._set_headers(region_info.token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def get_kubeblocks_storage_classes(self, region_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        获取 KubeBlocks StorageClass 列表
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/kubeblocks/storage-classes"
        self._set_headers(region_info.token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def get_kubeblocks_backup_repos(self, region_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        获取 KubeBlocks BackupRepo 列表
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/kubeblocks/backup-repos"
        self._set_headers(region_info.token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def create_kubeblocks_backup_repo(self, region_name: str, backup_repo: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        创建 KubeBlocks BackupRepo
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/kubeblocks/backup-repos"
        self._set_headers(region_info.token)
        res, body = self._post(url, self.default_headers, body=json.dumps(backup_repo), region=region_name)
        return res, body

    def update_kubeblocks_backup_repo(self, region_name: str, repo_name: str,
                                      backup_repo: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        更新 KubeBlocks BackupRepo
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += f"/v2/cluster/kubeblocks/backup-repos/{repo_name}"
        self._set_headers(region_info.token)
        res, body = self._put(url, self.default_headers, body=json.dumps(backup_repo), region=region_name)
        return res, body

    def delete_kubeblocks_backup_repo(self, region_name: str, repo_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        删除 KubeBlocks BackupRepo
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += f"/v2/cluster/kubeblocks/backup-repos/{repo_name}"
        self._set_headers(region_info.token)
        res, body = self._delete(url, self.default_headers, region=region_name)
        return res, body

    def create_kubeblocks_cluster(self, region_name: str, cluster_data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        创建 KubeBlocks 数据库集群
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/kubeblocks/clusters"
        self._set_headers(region_info.token)
        res, body = self._post(url, self.default_headers, body=json.dumps(cluster_data), region=region_name)
        return res, body

    def get_kubeblocks_connect_info(self, region_name: str, cluster_data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        获取 KubeBlocks 数据库集群连接信息
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/kubeblocks/clusters/connect-infos"
        self._set_headers(region_info.token)
        res, body = self._get(url, self.default_headers, body=json.dumps(cluster_data), region=region_name)
        return res, body

    def get_kubeblocks_cluster_detail(self, region_name: str, service_id: str,
                                      polling: bool = False) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        获取 KubeBlocks 集群详情
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += f"/v2/cluster/kubeblocks/clusters/{service_id}"
        self._set_headers(region_info.token)
        kwargs: Dict[str, Any] = {"region": region_name}
        if polling:
            kwargs.update({"connect_timeout": 3, "timeout": 5, "retries": 0})
        res, body = self._get(url, self.default_headers, **kwargs)
        return res, body

    def expansion_kubeblocks_cluster(self, region_name: str, service_id: str,
                                     scale_data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        伸缩 KubeBlocks 数据库集群
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += f"/v2/cluster/kubeblocks/clusters/{service_id}"
        self._set_headers(region_info.token)
        res, body = self._put(url, self.default_headers, body=json.dumps(scale_data), region=region_name)
        return res, body

    def update_kubeblocks_backup_config(self, region_name: str, service_id: str,
                                        backup_config: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        更新 KubeBlocks 集群的备份配置,
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += f"/v2/cluster/kubeblocks/clusters/{service_id}/backup-schedules"
        self._set_headers(region_info.token)
        res, body = self._put(url, self.default_headers, body=json.dumps(backup_config), region=region_name)
        return res, body

    def create_kubeblocks_manual_backup(self, region_name: str, service_id: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        创建 Cluster 的手动备份
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += f"/v2/cluster/kubeblocks/clusters/{service_id}/backups"
        self._set_headers(region_info.token)
        res, body = self._post(url, self.default_headers, region=region_name)
        return res, body

    def get_kubeblocks_backup_list(self, region_name: str, service_id: str, page: Optional[int] = None,
                                   page_size: Optional[int] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        获取 KubeBlocks 集群的备份列表
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += f"/v2/cluster/kubeblocks/clusters/{service_id}/backups"

        params = []
        if page:
            params.append(f"page={page}")
        if page_size:
            params.append(f"page_size={page_size}")

        if params:
            url += "?" + "&".join(params)

        self._set_headers(region_info.token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def delete_kubeblocks_backups(self, region_name: str, service_id: str,
                                  backups: Any) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        删除 KubeBlocks 集群的备份记录,
        backups 是需要删除的备份名称列表
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += f"/v2/cluster/kubeblocks/clusters/{service_id}/backups"
        request_body = {"backups": backups if isinstance(backups, list) else []}
        self._set_headers(region_info.token)
        res, body = self._delete(url, self.default_headers, body=json.dumps(request_body), region=region_name)
        return res, body

    def delete_kubeblocks_cluster(self, region_name: str, delete_data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        删除 KubeBlocks 集群
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/kubeblocks/clusters"
        self._set_headers(region_info.token)
        res, body = self._delete(url, self.default_headers, body=json.dumps(delete_data), region=region_name)
        return res, body

    def get_kubeblocks_cluster_events(self, region_name: str, service_id: str, page: int,
                                      page_size: int, polling: bool = False) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        获取 KubeBlocks 集群的事件（操作记录）列表
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        # 构造查询串，保持参数命名与现有 get_target_events 一致
        url += f"/v2/cluster/kubeblocks/clusters/{service_id}/events?page={int(page)}&page_size={int(page_size)}"
        self._set_headers(region_info.token)
        kwargs: Dict[str, Any] = {"region": region_name}
        if polling:
            kwargs.update({"connect_timeout": 3, "timeout": 8, "retries": 0})
        res, body = self._get(url, self.default_headers, **kwargs)
        return res, body

    def manage_cluster_status(self, region_name: str, service_ids: Any,
                              operation: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        管理 KubeBlocks 集群状态
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += "/v2/cluster/kubeblocks/clusters/actions"
        body = {
            "operation": operation,
            "service_ids": service_ids
        }
        self._set_headers(region_info.token)
        res, response_body = self._post(url, self.default_headers, body=json.dumps(body), region=region_name)
        return res, response_body

    def kubeblocks_cluster_pod_detail(self, region_name: str, service_id: str,
                                      pod_name: str) -> Optional[Dict[str, Any]]:
        """
        获取 KubeBlocks 集群的 pod 详情
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += f"/v2/cluster/kubeblocks/clusters/{service_id}/pods/{pod_name}/details"
        self._set_headers(region_info.token)
        _, body = self._get(url, self.default_headers, region=region_name)
        return body

    def get_kubeblocks_cluster_parameters(self, region_name: str, service_id: str, page: int = 1, page_size: int = 6,
                                          keyword: Optional[str] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        获取 KubeBlocks 数据库参数列表
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += f"/v2/cluster/kubeblocks/clusters/{service_id}/parameters"

        # 构建查询参数
        params = []
        if page:
            params.append(f"page={page}")
        if page_size:
            params.append(f"page_size={page_size}")
        if keyword and keyword.strip():
            params.append(f"keyword={keyword.strip()}")

        if params:
            url += "?" + "&".join(params)

        self._set_headers(region_info.token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def update_kubeblocks_cluster_parameters(self, region_name: str, service_id: str,
                                             body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        批量更新 KubeBlocks 数据库参数
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += f"/v2/cluster/kubeblocks/clusters/{service_id}/parameters"
        self._set_headers(region_info.token)
        res, response_body = self._post(url, self.default_headers, body=json.dumps(body), region=region_name)
        return res, response_body

    def restore_cluster_from_backup(self, region_name: str, old_service_id: str, new_service_id: str,
                                    backup_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """
        从备份恢复 cluster
        """
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url
        url += f"/v2/cluster/kubeblocks/clusters/{old_service_id}/restores"
        self._set_headers(region_info.token)

        body = {
            "backup_name": backup_name,
            "new_service_id": new_service_id
        }

        res, response_body = self._post(url, self.default_headers, body=json.dumps(body), region=region_name)
        return res, response_body

    def get_cluster_resource(self, region_name: str, path: str,
                             params: Optional[dict] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """代理 GET 请求到 /v2/cluster/{path}"""
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url + "/v2/cluster/" + path
        if params:
            query = "&".join("{}={}".format(k, v) for k, v in params.items())
            url = url + "?" + query
        self._set_headers(region_info.token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def post_cluster_resource(self, region_name: str, path: str, body: Any,
                              params: Optional[dict] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """代理 POST 请求到 /v2/cluster/{path}"""
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url + "/v2/cluster/" + path
        if params:
            query = "&".join("{}={}".format(k, v) for k, v in params.items())
            url = url + "?" + query
        self._set_headers(region_info.token)
        res, response_body = self._post(url, self.default_headers, body=body, region=region_name)
        return res, response_body

    def bootstrap_agent_kubeconfig(self, enterprise_id: str, region_name: str,
                                   data: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """Create a ServiceAccount-backed kubeconfig for rainbond-agent on the target region."""
        url, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region_name)
        url = url + "/v2/cluster/agent-kubernetes/bootstrap-credential"
        self._set_headers(token)
        res, response_body = self._post(url, self.default_headers, body=json.dumps(data), region=region_name)
        return res, response_body

    def bootstrap_agent_plugin_credential(self, enterprise_id: str, region_name: str,
                                          data: dict, user: Any) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """Store a generated kubeconfig in the rainbond-agent plugin backend."""
        url, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region_name)
        url = url + "/v2/platform/backend/plugins/rainbond-agent/api/v1/kubernetes/credentials/bootstrap"
        self._set_headers(token)
        headers = dict(self.default_headers)
        headers.update({
            "X-Copilot-User-Id": str(getattr(user, "user_id", "") or "system"),
            "X-Copilot-Username": str(getattr(user, "nick_name", "") or getattr(user, "user_name", "") or "system"),
            "X-Copilot-Roles": "enterprise_admin",
            "X-Copilot-Source-System": "rainbond-console",
            "X-Copilot-Enterprise-Id": enterprise_id,
            "X-Region-Name": region_name,
        })
        res, response_body = self._post(url, headers, body=json.dumps(data), region=region_name)
        return res, response_body

    def get_agent_plugin_encryption_status(self, enterprise_id: str, region_name: str,
                                           user: Any) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """Read rainbond-agent credential encryption state without returning key material."""
        url, token = self.__get_region_access_info_by_enterprise_id(enterprise_id, region_name)
        url = url + "/v2/platform/backend/plugins/rainbond-agent/api/v1/kubernetes/credentials/encryption/status"
        self._set_headers(token)
        headers = dict(self.default_headers)
        headers.update({
            "X-Copilot-User-Id": str(getattr(user, "user_id", "") or "system"),
            "X-Copilot-Username": str(getattr(user, "nick_name", "") or "system"),
            "X-Copilot-Roles": "enterprise_admin",
            "X-Copilot-Source-System": "rainbond-console",
            "X-Copilot-Enterprise-Id": enterprise_id,
            "X-Region-Name": region_name,
        })
        return self._get(url, headers, region=region_name)

    def delete_cluster_resource(self, region_name: str, path: str,
                                params: Optional[dict] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """代理 DELETE 请求到 /v2/cluster/{path}"""
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url + "/v2/cluster/" + path
        if params:
            query = "&".join("{}={}".format(k, v) for k, v in params.items())
            url = url + "?" + query
        self._set_headers(region_info.token)
        res, body = self._delete(url, self.default_headers, region=region_name)
        return res, body

    def put_cluster_resource(self, region_name: str, path: str, body: Any,
                             params: Optional[dict] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """代理 PUT 请求到 /v2/cluster/{path}"""
        region_info = self.get_region_info(region_name)
        if not region_info:
            raise ServiceHandleException("region not found")
        url = region_info.url + "/v2/cluster/" + path
        if params:
            query = "&".join("{}={}".format(k, v) for k, v in params.items())
            url = url + "?" + query
        self._set_headers(region_info.token)
        res, response_body = self._put(url, self.default_headers, body=body, region=region_name)
        return res, response_body

    def get_tenant_ns_resource_types(self, region_name: str,
                                     tenant_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取 namespace-scoped 资源类型列表"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/ns-resource-types".format(tenant_name)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def get_tenant_ns_resources(self, region_name: str, tenant_name: str,
                                params: Optional[dict] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取 namespace-scoped 资源列表"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/ns-resources".format(tenant_name)
        if params:
            query = "&".join("{}={}".format(k, v) for k, v in params.items())
            url = url + "?" + query
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def get_tenant_ns_resource(self, region_name: str, tenant_name: str, name: str,
                               params: Optional[dict] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取单个 namespace-scoped 资源"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/ns-resources/{}".format(tenant_name, name)
        if params:
            query = "&".join("{}={}".format(k, v) for k, v in params.items())
            url = url + "?" + query
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def post_tenant_ns_resource(self, region_name: str, tenant_name: str, body: Any, params: Optional[dict] = None,
                                content_type: Optional[str] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """创建 namespace-scoped 资源"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/ns-resources".format(tenant_name)
        if params:
            query = "&".join("{}={}".format(k, v) for k, v in params.items())
            url = url + "?" + query
        self._set_headers(token)
        headers = self.default_headers.copy()
        if content_type:
            headers["Content-Type"] = content_type
        res, response_body = self._post(url, headers, body=body, region=region_name)
        return res, response_body

    def put_tenant_ns_resource(self, region_name: str, tenant_name: str, name: str, body: Any,
                               params: Optional[dict] = None,
                               content_type: Optional[str] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """更新 namespace-scoped 资源"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/ns-resources/{}".format(tenant_name, name)
        if params:
            query = "&".join("{}={}".format(k, v) for k, v in params.items())
            url = url + "?" + query
        self._set_headers(token)
        headers = self.default_headers.copy()
        if content_type:
            headers["Content-Type"] = content_type
        res, response_body = self._put(url, headers, body=body, region=region_name)
        return res, response_body

    def delete_tenant_ns_resource(self, region_name: str, tenant_name: str, name: str,
                                  params: Optional[dict] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """删除 namespace-scoped 资源"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/ns-resources/{}".format(tenant_name, name)
        if params:
            query = "&".join("{}={}".format(k, v) for k, v in params.items())
            url = url + "?" + query
        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region_name)
        return res, body

    def get_tenant_helm_releases(self, region_name: str, tenant_name: str,
                                 namespace: Optional[str] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取 Helm release 列表"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/helm/releases".format(tenant_name)
        if namespace:
            url += "?namespace={}".format(namespace)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def install_tenant_helm_release(self, region_name: str, tenant_name: str,
                                    body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """安装 Helm release"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/helm/releases".format(tenant_name)
        self._set_headers(token)
        res, response_body = self._post(url, self.default_headers, body=json.dumps(body), region=region_name)
        return res, response_body

    def preview_tenant_helm_chart(self, region_name: str, tenant_name: str,
                                  body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """预览 Helm chart 信息与 values"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/helm/chart-preview".format(tenant_name)
        self._set_headers(token)
        res, response_body = self._post(url, self.default_headers, body=json.dumps(body), region=region_name)
        return res, response_body

    def get_tenant_helm_release_history(self, region_name: str, tenant_name: str, release_name: str,
                                        namespace: Optional[str] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取 Helm release 历史版本"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/helm/releases/{}/history".format(tenant_name, release_name)
        if namespace:
            url += "?namespace={}".format(namespace)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def get_tenant_helm_release_detail(self, region_name: str, tenant_name: str, release_name: str,
                                       namespace: Optional[str] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取 Helm release 详情"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/helm/releases/{}".format(tenant_name, release_name)
        if namespace:
            url += "?namespace={}".format(namespace)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def upgrade_tenant_helm_release(self, region_name: str, tenant_name: str, release_name: str,
                                    body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """升级 Helm release"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/helm/releases/{}".format(tenant_name, release_name)
        self._set_headers(token)
        res, response_body = self._put(url, self.default_headers, body=json.dumps(body), region=region_name)
        return res, response_body

    def rollback_tenant_helm_release(self, region_name: str, tenant_name: str, release_name: str,
                                     body: dict) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """回滚 Helm release"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/helm/releases/{}/rollback".format(tenant_name, release_name)
        self._set_headers(token)
        res, response_body = self._post(url, self.default_headers, body=json.dumps(body), region=region_name)
        return res, response_body

    def uninstall_tenant_helm_release(self, region_name: str, tenant_name: str, release_name: str,
                                      namespace: Optional[str] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """卸载 Helm release"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/helm/releases/{}".format(tenant_name, release_name)
        if namespace:
            url += "?namespace={}".format(namespace)
        self._set_headers(token)
        res, body = self._delete(url, self.default_headers, region=region_name)
        return res, body

    def get_resource_center_workload_detail(self, region_name: str, tenant_name: str, resource: str, name: str,
                                            params: Optional[dict] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取资源中心工作负载详情"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/resource-center/workloads/{}/{}".format(tenant_name, resource, name)
        if params:
            query = "&".join("{}={}".format(k, v) for k, v in params.items())
            url = url + "?" + query
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def get_resource_center_pod_detail(self, region_name: str, tenant_name: str,
                                       pod_name: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取资源中心容器组详情"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/resource-center/pods/{}".format(tenant_name, pod_name)
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def get_resource_center_events(self, region_name: str, tenant_name: str,
                                   params: Optional[dict] = None) -> Tuple[Any, Optional[Dict[str, Any]]]:
        """获取资源中心对象事件"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/resource-center/events".format(tenant_name)
        if params:
            query = "&".join("{}={}".format(k, v) for k, v in params.items())
            url = url + "?" + query
        self._set_headers(token)
        res, body = self._get(url, self.default_headers, region=region_name)
        return res, body

    def get_resource_center_pod_log(self, region_name: str, tenant_name: str, pod_name: str,
                                    params: Optional[dict] = None) -> Any:
        """获取资源中心容器组日志流"""
        url, token = self.__get_region_access_info(tenant_name, region_name)
        url += "/v2/tenants/{}/resource-center/pods/{}/logs".format(tenant_name, pod_name)
        if params:
            query = "&".join("{}={}".format(k, v) for k, v in params.items())
            url = url + "?" + query
        self._set_headers(token)
        resp, _ = self._get(url, self.default_headers, region=region_name, preload_content=False)
        return resp
