# -*- coding: utf8 -*-
"""
  Created on 18/1/15.
"""
import logging
from typing import Any

from rest_framework.request import Request

from console.constants import LogConstants
from console.services.app_actions import event_service, log_service, ws_service
from console.services.event_dependencies import populate_event_dependencies
from console.services.kubeblocks_service import kubeblocks_service
from console.views.app_config.base import AppBaseView
from console.views.base import RegionTenantHeaderView
from console.utils.cache_decorators import never_cache
from rest_framework.response import Response
from www.models.main import TenantServiceInfo
from www.utils.return_message import error_message, general_message

logger = logging.getLogger("default")


class AppEventView(AppBaseView):
    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        获取组件的event事件
        ---
        parameters:
            - name: tenantName
              description: 租户名
              required: true
              type: string
              paramType: path
            - name: serviceAlias
              description: 组件别名
              required: true
              type: string
              paramType: path
            - name: page
              description: 页号
              required: false
              type: integer
              paramType: query
            - name: page_size
              description: 每页大小
              required: false
              type: integer
              paramType: query
            - name: start_time
              description: 起始时间
              required: false
              type: string
              paramType: query
        """
        page = request.GET.get("page", 1)
        page_size = request.GET.get("page_size", 6)
        start_time = request.GET.get("start_time", None)

        # kubeblocks_component 需要独立获取 event 并合并至 rainbond event
        try:
            if self.service.extend_method == 'kubeblocks_component':
                events, total, has_next = kubeblocks_service.merge_region_and_kb_events('service',
                                                                                        self.service.service_id,
                                                                                        self.tenant,
                                                                                        self.service.service_region,
                                                                                        self.service,
                                                                                        int(page),
                                                                                        int(page_size),
                                                                                        polling=True)
                result = general_message(200, "success", "查询成功", list=events, total=total, has_next=has_next)
                return Response(result, status=result["code"])
        except Exception as e:
            # 若出现异常，回退到原有逻辑，避免影响原功能
            logger.exception(f"KubeBlocks 合并事件失败: {e}")

        # NOTE: start_time GET param is Optional; service expects str (legacy mismatch, backlog).
        events, has_next = event_service.get_service_event(self.tenant, self.service, int(page), int(page_size),
                                                           start_time)  # type: ignore[arg-type]

        result = general_message(200, "success", "查询成功", list=events, has_next=has_next)
        return Response(result, status=result["code"])


class AppEventLogView(AppBaseView):
    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        获取组件的event的详细日志
        ---
        parameters:
            - name: tenantName
              description: 租户名
              required: true
              type: string
              paramType: path
            - name: serviceAlias
              description: 组件别名
              required: true
              type: string
              paramType: path
            - name: level
              description: 日志等级
              required: false
              type: string
              paramType: query
            - name: event_id
              description: 时间id
              required: true
              type: string
              paramType: query
        """
        level = request.GET.get("level", LogConstants.INFO)
        event_id = request.GET.get("event_id", None)
        if not event_id:
            return Response(general_message(400, "params error", "请指明具体操作事件"), status=400)

        log_list = event_service.get_service_event_log(self.tenant, self.service, level, event_id)
        result = general_message(200, "success", "查询成功", list=log_list)
        return Response(result, status=result["code"])


class AppLogView(AppBaseView):
    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        获取组件的日志
        ---
        parameters:
            - name: tenantName
              description: 租户名
              required: true
              type: string
              paramType: path
            - name: serviceAlias
              description: 组件别名
              required: true
              type: string
              paramType: path
            - name: action
              description: 日志类型（目前只有一个 service）
              required: false
              type: string
              paramType: query
            - name: lines
              description: 日志数量，默认为100
              required: false
              type: integer
              paramType: query

        """
        action = request.GET.get("action", "service")
        lines = request.GET.get("lines", 100)

        code, msg, log_list = log_service.get_service_logs(self.tenant, self.service, action, int(lines))
        if code != 200:
            return Response(general_message(code, "query service log error", msg), status=code)
        result = general_message(200, "success", "查询成功", list=log_list)
        return Response(result, status=result["code"])


class AppLogInstanceView(AppBaseView):
    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        获取日志websocket信息
        ---
        parameters:
            - name: tenantName
              description: 租户名
              required: true
              type: string
              paramType: path
            - name: serviceAlias
              description: 组件别名
              required: true
              type: string
              paramType: path
        """
        code, msg, host_id = log_service.get_docker_log_instance(self.tenant, self.service)
        web_socket_url = ws_service.get_log_instance_ws(request, self.service.service_region)
        bean: dict = {"web_socket_url": web_socket_url}
        if code == 200:
            web_socket_url += "?host_id={0}".format(host_id)
            bean["host_id"] = host_id
            bean["web_socket_url"] = web_socket_url
        result = general_message(200, "success", "查询成功", bean=bean)
        return Response(result, status=result["code"])


class AppHistoryLogView(AppBaseView):
    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        获取组件历史日志
        ---
        parameters:
            - name: tenantName
              description: 租户名
              required: true
              type: string
              paramType: path
            - name: serviceAlias
              description: 组件别名
              required: true
              type: string
              paramType: path
        """

        code, msg, file_list = log_service.get_history_log(self.tenant, self.service)
        log_domain_url = ws_service.get_log_domain(request, self.service.service_region)
        if code != 200 or file_list is None:
            file_list = []

        file_urls = [{"file_name": f["filename"], "file_url": log_domain_url + "/" + f["relative_path"]} for f in file_list]

        result = general_message(200, "success", "查询成功", list=file_urls)
        return Response(result, status=result["code"])


class AppEventsView(RegionTenantHeaderView):
    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        获取作用对象的event事件
        ---
        parameters:
            - name: tenantName
              description: 租户名
              required: true
              type: string
              paramType: path
            - name: target
              description: 作用对象
              required: true
              type: string
              paramType: path
            - name: targetAlias
              description: 作用对象别名
              required: true
              type: string
              paramType: path
            - name: page
              description: 页号
              required: false
              type: integer
              paramType: query
            - name: page_size
              description: 每页大小
              required: false
              type: integer
              paramType: query
        """
        page = request.GET.get("page", 1)
        page_size = request.GET.get("page_size", 6)
        target = request.GET.get("target", "")
        targetAlias = request.GET.get("targetAlias", "")
        if targetAlias == "":
            target = "tenant"
            targetAlias = self.tenant.tenant_name
        if target == "service":
            services = TenantServiceInfo.objects.filter(service_alias=targetAlias, tenant_id=self.tenant.tenant_id)
            if len(services) > 0:
                self.service = services[0]
                target_id = self.service.service_id
                if self.service.extend_method == 'kubeblocks_component':
                    events, total, has_next = kubeblocks_service.merge_region_and_kb_events(target,
                                                                                            target_id,
                                                                                            self.tenant,
                                                                                            self.service.service_region,
                                                                                            self.service,
                                                                                            int(page),
                                                                                            int(page_size),
                                                                                            polling=True)
                    result = general_message(200, "success", "查询成功", list=events, total=total, has_next=has_next)
                else:
                    events, total, has_next = event_service.get_target_events(
                        target, target_id, self.tenant, self.service.service_region,
                        int(page), int(page_size), polling=True)
                    events = event_service.merge_vm_restore_event(events, self.tenant, self.service, int(page))
                    populate_event_dependencies(events, self.tenant.tenant_id, include_empty=True)
                    result = general_message(200, "success", "查询成功", list=events, total=total, has_next=has_next)
            else:
                result = general_message(200, "success", "查询成功", list=[], total=0, has_next=False)
        elif target == "tenant":
            target_id = self.tenant.tenant_id
            region = self.response_region
            events, total, has_next = event_service.get_target_events(target, target_id, self.tenant, region, int(page),
                                                                      int(page_size), polling=True)
            result = general_message(200, "success", "查询成功", list=events, total=total, has_next=has_next)
        return Response(result, status=result["code"])


class AppEventsLogView(RegionTenantHeaderView):
    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        获取作用对象的event事件
        ---
        parameters:
            - name: tenantName
              description: 租户名
              required: true
              type: string
              paramType: path
            - name: eventId
              description: 事件ID
              required: true
              type: string
              paramType: path
        """
        try:
            event_id = kwargs.get("eventId", "")
            if event_id == "":
                result = general_message(400, "error", "event_id is required")
                return Response(result, status=400)
            from console.services.build_feedback import (
                BuildFeedbackError,
                component_build_feedback_service,
            )
            component_build_feedback_service.verify_event_log_access(
                user=self.user,
                tenant=self.tenant,
                region_name=self.response_region,
                event_id=event_id,
                is_enterprise_admin=bool(getattr(self, "is_enterprise_admin", False)),
                perm_apps=getattr(self, "perm_apps", None),
                service_alias=request.GET.get("service_alias"),
            )
            log_content = event_service.get_event_log(self.tenant, self.response_region, event_id)
            result = general_message(200, "success", "查询成功", list=log_content)
        except BuildFeedbackError as e:
            result = general_message(e.status_code, e.msg, e.msg_show)
            return Response(result, status=e.status_code)
        except Exception as e:
            logger.exception(e)
            result = error_message(
                getattr(e, "msg", getattr(e, "message", str(e))))  # type: ignore[attr-defined]  # NOTE: py2 Exception.message
        return Response(result, status=result["code"])
