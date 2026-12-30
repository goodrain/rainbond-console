# -*- coding: utf8 -*-
"""
  Created on 2018/6/21.
"""
import logging
import operator
from typing import Any

from django.core.paginator import Paginator
from console.utils.cache_decorators import never_cache
from rest_framework.request import Request
from rest_framework.response import Response

from console.repositories.virtual_machine import vm_repo
from console.services.build_feedback import select_latest_build_summary
from console.views.app_config.base import AppBaseView
from www.apiclient.regionapi import RegionInvokeApi
from www.utils.return_message import general_message

logger = logging.getLogger("default")

region_api = RegionInvokeApi()

BUILD_KIND_MAP = {
    "build_from_source_code": "源码构建",
    "build_from_image": "镜像构建",
    "build_from_market_image": "云市镜像构建",
    "build_from_market_slug": "云市slug包构建"
}


class AppVersionsView(AppBaseView):
    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        获取组件的构建版本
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
        page = request.GET.get("page_num", 1)
        page_size = request.GET.get("page_size", 10)
        body = region_api.get_service_build_versions(self.response_region, self.tenant.tenant_name, self.service.service_alias)
        # NOTE: region_api may return None; indexing assumes dict (index backlog).
        build_version_sort = body["bean"]["list"]  # type: ignore[index]
        run_version = body["bean"]["deploy_version"]  # type: ignore[index]
        total_num_list = list()
        for build_version_info in build_version_sort:
            if build_version_info["final_status"] in ("success", "failure"):
                total_num_list.append(build_version_info)
        total_num = len(total_num_list)
        success_num = 0
        failure_num = 0
        for build_info in build_version_sort:
            if build_info["final_status"]:
                if build_info["final_status"] == "success":
                    success_num += 1
                else:
                    failure_num += 1
        latest_build = select_latest_build_summary(build_version_sort)
        build_version_sort.sort(key=operator.itemgetter('build_version'), reverse=True)
        paginator = Paginator(build_version_sort, page_size)
        build_version_list = paginator.page(int(page)).object_list
        versions_info = build_version_list
        version_list = []
        vm_image = ""
        if self.service.extend_method == "vm":
            vm_image = vm_repo.get_vm_name_by_tenant_id_image(self.tenant.tenant_id, self.service.image)
        for info in versions_info:
            repo_url = info["repo_url"]
            if repo_url and repo_url[0] == "/":
                kind = "本地文件"
            else:
                # NOTE: BUILD_KIND_MAP.get may return None; kind inferred str (assignment backlog).
                kind = BUILD_KIND_MAP.get(info["kind"])  # type: ignore[assignment]
            version = {
                "event_id": info["event_id"],
                "build_version": info["build_version"],
                "kind": kind,
                "service_type": info["delivered_type"],
                "repo_url": repo_url,
                "create_time": info["create_time"],
                "status": info["final_status"],
                "build_user": "",
                # source code
                "code_commit_msg": info["code_commit_msg"],
                "code_version": info["code_version"],
                "code_branch": info.get("code_branch", "未知"),
                "code_commit_author": info["code_commit_author"],
                # image
                "image_repo": info["image_repo"],
                "image_domain": info.get("image_domain") if info.get("image_domain", "") else "docker.io",
                "image_tag": info.get("image_tag") if info.get("image_tag", "") else "latest",
                "vm_image": vm_image,
                "vm_source_media": info.get("vm_source_media") if info.get("vm_source_media") in ("iso", "disk") else "",
            }

            if info["finish_time"] != "0001-01-01T00:00:00Z":
                version["finish_time"] = info["finish_time"]
            else:
                version["finish_time"] = ""

            version_list.append(version)
        res_versions = sorted(version_list, key=lambda version: version["build_version"], reverse=True)
        for res_version in res_versions:
            # 1:support upgrade
            # -1: support rollback
            # 2: do not support upgrade and rollback
            if res_version["status"] == "failure" or run_version == "":
                upgrade_or_rollback = 2
            else:
                # get deploy version from region
                if res_version["status"] == "failure":
                    upgrade_or_rollback = 2
                elif int(res_version["build_version"]) > int(run_version):
                    upgrade_or_rollback = 1
                elif int(res_version["build_version"]) == int(run_version):
                    upgrade_or_rollback = 0
                else:
                    upgrade_or_rollback = -1
            res_version.update({"upgrade_or_rollback": upgrade_or_rollback})
        is_upgrade = False
        if res_versions and run_version != "":
            latest_version = res_versions[0]["build_version"]
            if int(latest_version) > int(run_version):
                is_upgrade = True
        bean = {
            "is_upgrade": is_upgrade,
            "current_version": run_version,
            "success_num": str(success_num),
            "failure_num": str(failure_num),
            "latest_build": latest_build,
        }
        result = general_message(200, "success", "查询成功", bean=bean, list=res_versions, total=str(total_num))
        return Response(result, status=result["code"])


class AppVersionManageView(AppBaseView):
    @never_cache
    def delete(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        删除组件的某次构建版本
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
            - name: version_id
              description: 版本ID
              required: true
              type: string
              paramType: path

        """
        version_id = kwargs.get("version_id", None)
        if not version_id:
            return Response(general_message(400, "attr_name not specify", "请指定需要删除的具体版本"))
        body = {"operator": str(self.user.nick_name)}
        region_api.delete_service_build_version(self.response_region, self.tenant.tenant_name, self.service.service_alias,
                                                version_id, body)
        # event_repo.delete_event_by_build_version(self.service.service_id, version_id)
        result = general_message(200, "success", "删除成功")
        return Response(result, status=result["code"])

    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        获取组件的某个具体版本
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
            - name: version_id
              description: 版本id
              required: true
              type: string
              paramType: path

        """
        version_id = kwargs.get("version_id", None)
        if not version_id:
            return Response(general_message(400, "attr_name not specify", "请指定需要查询的具体版本"))

        res, body = region_api.get_service_build_version_by_id(self.response_region, self.tenant.tenant_name,
                                                               self.service.service_alias, version_id)
        data = body['bean']  # type: ignore[index]

        result = general_message(200, "success", "查询成功", bean={"is_exist": data["status"]})
        return Response(result, status=result["code"])
