# -*- coding: utf8 -*-
"""
  Created by leon on 18/1/5.
"""
import logging
from typing import Any, List, Optional, cast
from urllib.parse import unquote, urlsplit

from console.utils.cache_decorators import never_cache
from rest_framework.request import Request
from rest_framework.response import Response
from django.db import transaction
from console.exception.bcode import ErrK8sComponentNameExists, ErrVMImageNameExists
from console.exception.main import ResourceNotEnoughException, ServiceHandleException
from console.repositories.virtual_machine import vm_repo
from console.services.app import app_service
from console.services.enterprise_first_deploy_service import enterprise_first_deploy_service
from console.services.virtual_machine import (
    VM_BUILDER_REQUIRED_DISK_FORMATS,
    VM_PLAIN_DISK_FORMATS,
    VM_SOURCE_WRAPPER_FORMATS,
    vms,
)
from console.services.vm_boot_source import is_valid_vm_runtime_image_name
from console.services.app_config import port_service
from console.views.base import RegionTenantHeaderView
from www.utils.return_message import general_message
from console.services.group_service import group_service
from www.models.main import TenantServiceInfo

logger = logging.getLogger("default")
PUBLIC_VM_IMAGES = {
    "ubuntu-22.04.5-lts": {
        "url": (
            "https://mirrors.tuna.tsinghua.edu.cn/ubuntu-releases/22.04/"
            "ubuntu-22.04.5-live-server-amd64.iso"
        ),
        "os_name": "Ubuntu 22.04.5 LTS"
    },
    "debian-13.4.0-standard": {
        "url": (
            "https://mirrors.tuna.tsinghua.edu.cn/debian-cd/current-live/amd64/iso-hybrid/"
            "debian-live-13.4.0-amd64-standard.iso"
        ),
        "os_name": "Debian 13.4.0 Standard"
    },
    "centos-stream-9-dvd1": {
        "url": (
            "https://mirrors.tuna.tsinghua.edu.cn/centos-stream/9-stream/BaseOS/x86_64/iso/"
            "CentOS-Stream-9-latest-x86_64-dvd1.iso"
        ),
        "os_name": "CentOS Stream 9 DVD1"
    }
}
PUBLIC_VM_IMAGES_ARM64 = {
    "ubuntu-22.04.5-lts-arm64": {
        "url": (
            "https://cdimage.ubuntu.com/releases/22.04/release/"
            "ubuntu-22.04.5-live-server-arm64.iso"
        ),
        "os_name": "Ubuntu 22.04.5 LTS (ARM64)"
    },
    "debian-13.8.0-arm64": {
        "url": (
            "https://mirrors.tuna.tsinghua.edu.cn/debian-cd/current/arm64/iso-cd/"
            "debian-13.8.0-arm64-netinst.iso"
        ),
        "os_name": "Debian 13.8.0 (ARM64)"
    },
    "centos-stream-9-dvd1-arm64": {
        "url": (
            "https://mirrors.tuna.tsinghua.edu.cn/centos-stream/9-stream/BaseOS/aarch64/iso/"
            "CentOS-Stream-9-latest-aarch64-dvd1.iso"
        ),
        "os_name": "CentOS Stream 9 DVD1 (ARM64)"
    }
}
PUBLIC_VM_IMAGES_BY_ARCH = {
    "amd64": PUBLIC_VM_IMAGES,
    "arm64": {
        **PUBLIC_VM_IMAGES_ARM64,
        "ubuntu-22.04.5-lts": PUBLIC_VM_IMAGES_ARM64["ubuntu-22.04.5-lts-arm64"],
        "debian-13.4.0-standard": PUBLIC_VM_IMAGES_ARM64["debian-13.8.0-arm64"],
        "debian-13-arm64": PUBLIC_VM_IMAGES_ARM64["debian-13.8.0-arm64"],
        "centos-stream-9-dvd1": PUBLIC_VM_IMAGES_ARM64["centos-stream-9-dvd1-arm64"],
    },
}
PUBLIC_VM_IMAGE_NAMES = set(PUBLIC_VM_IMAGES.keys()) | set(PUBLIC_VM_IMAGES_ARM64.keys())


def resolve_public_vm_image(image_name: str, arch: str) -> Optional[dict]:
    normalized_arch = (arch or "").strip().lower()
    catalog = PUBLIC_VM_IMAGES_BY_ARCH.get(normalized_arch, PUBLIC_VM_IMAGES)
    return catalog.get(image_name) or PUBLIC_VM_IMAGES_ARM64.get(image_name) or PUBLIC_VM_IMAGES.get(image_name)


class VMRunCreateView(RegionTenantHeaderView):
    @never_cache
    @transaction.atomic
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        vm image 创建组件
        ---
        parameters:
            - name: tenantName
              description: 租户名
              required: true
              type: string
              paramType: path
            - name: group_id
              description: 组id
              required: true
              type: string
              paramType: form
            - name: service_cname
              description: 组件名称
              required: true
              type: string
              paramType: form
            - name: docker_cmd
              description: docker运行命令
              required: true
              type: string
              paramType: form
            - name: image_type
              description: 创建方式 docker_run或docker_image
              required: true
              type: string
              paramType: form

        """
        group_id = request.data.get("group_id", -1)
        service_cname = request.data.get("service_cname", None)
        k8s_component_name = request.data.get("k8s_component_name", "")
        arch = request.data.get("arch", "amd64")
        image_name = request.data.get("image_name", "")
        source_type = request.data.get("source_type", "")
        asset_id = request.data.get("asset_id", "")
        event_id = request.data.get("event_id", "")
        vm_url = request.data.get("vm_url", "")
        source_format = request.data.get("format", "")
        try:
            source_format = vms.normalize_vm_source_format(source_format)
        except ValueError:
            return Response(general_message(400, "invalid VM image format", "不支持的虚拟机镜像格式"), status=400)
        boot_mode = request.data.get("boot_mode", "")
        if isinstance(arch, str) and arch.strip().lower() == "arm64":
            if not boot_mode or str(boot_mode).strip().lower() in ("bios", "legacy"):
                boot_mode = "uefi"
        requested_os_name = request.data.get("os_name", "")
        os_family = request.data.get("os_family", "")
        login_method = request.data.get("login_method")
        login_password = request.data.get("login_password", "")
        ssh_username = request.data.get("ssh_username", "")
        ssh_public_key = request.data.get("ssh_public_key", "")
        gpu_enabled = request.data.get("gpu_enabled", False)
        gpu_resources = request.data.get("gpu_resources", [])
        gpu_count = request.data.get("gpu_count", 1 if gpu_enabled else 0)
        usb_enabled = request.data.get("usb_enabled", False)
        usb_resources = request.data.get("usb_resources", [])
        if not isinstance(image_name, str):
            return Response(
                general_message(
                    400,
                    "invalid vm image name",
                    "虚拟机镜像名称必须为字符串，长度为 1-128 个字符，首字符必须为字母、数字或下划线"),
                status=400)
        if not isinstance(event_id, str) or not isinstance(vm_url, str):
            return Response(
                general_message(400, "invalid vm import source", "event_id 和 vm_url 必须为字符串"),
                status=400)
        if (not isinstance(requested_os_name, str) or not isinstance(os_family, str)):
            return Response(
                general_message(400, "invalid vm guest metadata", "虚拟机操作系统信息格式不正确"),
                status=400)
        try:
            event_id, vm_url = vms.normalize_vm_create_source(event_id, vm_url)
        except ValueError:
            return Response(general_message(400, "invalid VM import source", "请选择单一有效URL或上传来源，上传ID必须为安全标识"), status=400)
        requested_os_name = requested_os_name.strip()
        os_family = os_family.strip()
        has_import_source = bool(event_id or vm_url)
        runtime_config = {
            "gpu_enabled": gpu_enabled,
            "gpu_resources": gpu_resources,
            "gpu_count": gpu_count,
            "usb_enabled": usb_enabled,
            "usb_resources": usb_resources,
        }
        asset_created = False
        restore_plan = None
        public_vm_meta = resolve_public_vm_image(image_name, arch)
        if has_import_source and not is_valid_vm_runtime_image_name(image_name):
            return Response(
                general_message(
                    400,
                    "invalid vm image name",
                    "虚拟机镜像名称长度为 1-128 个字符，首字符必须为字母、数字或下划线，"
                    "其余字符仅支持字母、数字、下划线、点和连字符"),
                status=400)
        validation_asset = None
        if not has_import_source:
            if asset_id:
                validation_asset = vm_repo.get_vm_image_instance_by_id(self.tenant.tenant_id, asset_id)
            if not validation_asset and image_name:
                validation_asset = vm_repo.get_vm_image_instance_by_tenant_id_and_name(self.tenant.tenant_id, image_name)
        qualified_disk_media = {}
        qualified_asset_identity = None
        if validation_asset:
            media = vms._resolve_vm_source_media(validation_asset,
                                                 region_name=self.response_region,
                                                 tenant_name=self.tenant.tenant_name)
            if media.get("vm_source_media") == "disk" and media.get("vm_source_media_status") == "verified":
                qualified_disk_media = media
                qualified_asset_identity = tuple(
                    getattr(validation_asset, key) for key in ("ID", "tenant_id", "image_url", "format"))
        try:
            known_format = vms.normalize_vm_source_format(
                qualified_disk_media["effective_format"] if qualified_disk_media else vms.infer_vm_boot_source_format(
                    asset=validation_asset,
                    image_name=image_name,
                    image_url=vm_url,
                    source_uri=vm_url or ("/grdata/package_build/temp/events/{}".format(event_id) if event_id else ""),
                    region_name=self.response_region,
                    tenant_name=self.tenant.tenant_name))
            # A client cannot disguise a source requiring Builder as QCOW2/raw
            # to bypass validation/publication or gain cloud-init trust.
            if known_format in VM_BUILDER_REQUIRED_DISK_FORMATS and source_format and source_format != known_format:
                raise ValueError("VM image format conflicts with source")
            actual_input = "" if qualified_disk_media else vm_url if has_import_source else (
                getattr(validation_asset, "source_uri", "") if known_format in VM_BUILDER_REQUIRED_DISK_FORMATS else "")
            root_metadata = vms._extract_root_disk_payload(asset=validation_asset) if validation_asset else None
            declared_by_server = validation_asset and ((root_metadata or {}).get("format")
                                                       or getattr(validation_asset, "format", ""))
            validation_format = vms.normalize_vm_source_format(
                known_format if declared_by_server else source_format or known_format, actual_input)
        except ValueError:
            return Response(general_message(400, "invalid VM image format", "不支持的虚拟机镜像格式"), status=400)
        source_format = validation_format
        password_bootstrap_supported = False
        if login_method == "password":
            try:
                capabilities = vms.get_vm_capabilities(self.response_region, self.tenant.tenant_name)
            except Exception:
                return Response(
                    general_message(
                        409,
                        "VM password bootstrap unavailable",
                        "当前数据中心尚未启用 Ubuntu 密码登录方式",
                    ),
                    status=409,
                )
            password_bootstrap_supported = (
                isinstance(capabilities, dict) and capabilities.get("password_bootstrap_supported") is True
            )
            if not password_bootstrap_supported:
                return Response(
                    general_message(
                        409,
                        "VM password bootstrap unavailable",
                        "当前数据中心尚未启用 Ubuntu 密码登录方式",
                    ),
                    status=409,
                )
        bootstrap_format = validation_format
        if validation_asset:
            source_extra = vms._load_json(getattr(validation_asset, "extra_json", ""), {})
            origin_format = source_extra.get("source_format", "") if isinstance(source_extra, dict) else ""
            for value in (origin_format, getattr(validation_asset, "format", "")):
                value = str(value or "").strip().lower()
                if value in VM_BUILDER_REQUIRED_DISK_FORMATS:
                    bootstrap_format = value
                    break
        try:
            login_bootstrap = vms.prepare_vm_login_bootstrap(
                login_method=login_method,
                ssh_username=ssh_username,
                ssh_public_key=ssh_public_key,
                login_password=login_password,
                source_type=source_type,
                vm_url=vm_url,
                image_format=bootstrap_format,
                arch=arch,
                boot_mode=boot_mode,
                os_name=requested_os_name,
                os_family=os_family,
                password_bootstrap_supported=password_bootstrap_supported,
            )
        except ValueError as err:
            return Response(general_message(400, "invalid VM login bootstrap", str(err)), status=400)
        ssh_username = login_bootstrap["ssh_username"]
        ssh_public_key = login_bootstrap["ssh_public_key"]
        login_password_hash = login_bootstrap["login_password_hash"]
        runtime_config = {
            **runtime_config,
            "ssh_username": ssh_username,
            "ssh_public_key": ssh_public_key,
            "login_password_hash": login_password_hash,
        }
        del login_password
        tracker = enterprise_first_deploy_service.safe_begin_deploy_tracking(
            enterprise_id=getattr(self.tenant, "enterprise_id", ""),
            tenant_name=getattr(self.tenant, "tenant_name", ""),
            region_name=self.response_region,
            deploy_type=enterprise_first_deploy_service.DEPLOY_TYPE_VIRTUAL_MACHINE,
            operator=getattr(self.user, "nick_name", ""),
            source_language="virtual-machine",
            trigger="vm_create",
            attempt_id=enterprise_first_deploy_service.get_attempt_id_from_request(request),
            app_context={
                "app_id": group_id,
                "component_count": 1,
            },
            workload_context=enterprise_first_deploy_service.build_virtual_machine_workload_context({
                "arch": arch,
                "image_name": image_name,
                "asset_id": asset_id,
                "boot_mode": boot_mode,
            }))
        if k8s_component_name and app_service.is_k8s_component_name_duplicate(group_id, k8s_component_name):
            enterprise_first_deploy_service.safe_mark_failure(
                tracker,
                reason="K8s component name already exists",
                failure_stage=enterprise_first_deploy_service.FAILURE_STAGE_PREFLIGHT)
            raise ErrK8sComponentNameExists
        try:
            vms.ensure_vm_platform_running(self.tenant.enterprise_id, self.response_region)
            vms.validate_vm_runtime_config(runtime_config)
            asset = None
            guest_os_name = ""
            boot_source_format = source_format or ""
            if has_import_source:
                asset = vm_repo.get_vm_image_instance_by_tenant_id_and_name(self.tenant.tenant_id, image_name)
                if asset:
                    if image_name in PUBLIC_VM_IMAGE_NAMES:
                        image = asset.image_url
                        asset_id = asset.ID
                    else:
                        raise ErrVMImageNameExists
                else:
                    image = self.tenant.namespace + ":" + image_name
                    resolved_source_type = source_type
                    if not resolved_source_type:
                        if event_id:
                            resolved_source_type = "upload"
                        elif image_name in PUBLIC_VM_IMAGE_NAMES:
                            resolved_source_type = "public"
                        else:
                            resolved_source_type = "url"
                    source_uri = vm_url or "/grdata/package_build/temp/events/{}".format(event_id)
                    os_name = requested_os_name or image_name
                    if resolved_source_type == "public" and public_vm_meta:
                        source_uri = public_vm_meta["url"]
                        os_name = public_vm_meta["os_name"]
                    asset = vms.create_vm_image_asset(
                        self.tenant.tenant_id,
                        image_name,
                        image,
                        source_type=resolved_source_type,
                        source_uri=source_uri,
                        format=source_format,
                        arch=arch,
                        os_name=os_name,
                        build_event_id=event_id,
                        is_public_template=resolved_source_type == "public",
                        boot_mode=boot_mode,
                        extra={
                            "created_from": "vm_run"
                        })
                    asset_created = True
                    asset_id = asset.ID
                if not boot_source_format:
                    boot_source_format = vms.infer_vm_boot_source_format(
                        asset=asset,
                        image_name=image_name,
                        image_url=image,
                        source_uri=vm_url or getattr(asset, "source_uri", ""),
                        region_name=self.response_region,
                        tenant_name=self.tenant.tenant_name,
                    )
                guest_os_name = requested_os_name or getattr(asset, "os_name", "") or image_name
            else:
                if asset_id:
                    asset = vm_repo.get_vm_image_instance_by_id(self.tenant.tenant_id, asset_id)
                if not asset and image_name:
                    asset = vm_repo.get_vm_image_instance_by_tenant_id_and_name(self.tenant.tenant_id, image_name)
                if qualified_disk_media and (not asset or tuple(
                        getattr(asset, key) for key in ("ID", "tenant_id", "image_url", "format")) != qualified_asset_identity):
                    raise ValueError("VM asset changed during creation")
                if asset and not vms.is_vm_asset_ready(asset):
                    enterprise_first_deploy_service.safe_mark_failure(
                        tracker,
                        reason="虚拟机镜像导出尚未完成，请稍后再试",
                        failure_stage=enterprise_first_deploy_service.FAILURE_STAGE_PREFLIGHT)
                    return Response(general_message(409, "vm image not ready", "虚拟机镜像导出尚未完成，请稍后再试"), status=409)
                image = asset.image_url if asset else ""
                if asset:
                    asset_id = asset.ID
                    if not image_name:
                        image_name = getattr(asset, "name", "") or image_name
                    if not guest_os_name:
                        guest_os_name = requested_os_name or getattr(asset, "os_name", "") or image_name
                    if not boot_source_format:
                        boot_source_format = vms.infer_vm_boot_source_format(
                            asset=asset,
                            image_name=image_name,
                            image_url=image,
                            source_uri=getattr(asset, "source_uri", ""),
                            region_name=self.response_region,
                            tenant_name=self.tenant.tenant_name,
                        )
                if not image:
                    enterprise_first_deploy_service.safe_mark_failure(
                        tracker,
                        reason="虚拟机镜像不存在",
                        failure_stage=enterprise_first_deploy_service.FAILURE_STAGE_PREFLIGHT)
                    return Response(general_message(404, "vm image not found", "虚拟机镜像不存在"), status=404)
                if not has_import_source:
                    if qualified_disk_media:
                        # Only the normal Region's same-team/current-version proof
                        # authorizes reusing a published disk without its old input.
                        boot_source = {"image": qualified_disk_media["source_delivered_path"], "vm_url": ""}
                    elif boot_source_format in VM_BUILDER_REQUIRED_DISK_FORMATS:
                        if not is_valid_vm_runtime_image_name(image_name):
                            raise ValueError("invalid VM image name")
                        # Re-verify these disk assets from their stored original
                        # source; ready/OCI metadata is not validation evidence.
                        original_source = vms.resolve_vm_disk_build_source(self.tenant.tenant_id, asset, boot_source_format)
                        boot_source = vms.resolve_vm_boot_source(self.tenant, image_name, original_source)
                    else:
                        boot_source = vms.resolve_vm_boot_source(self.tenant,
                                                                 image_name,
                                                                 image,
                                                                 source_uri=getattr(asset, "source_uri", ""))
                    image = boot_source["image"]
                    if boot_source["vm_url"]:
                        vm_url = boot_source["vm_url"]
            boot_mode = vms.resolve_vm_boot_mode(
                requested_boot_mode=boot_mode,
                asset=asset,
                runtime_config=runtime_config,
                image_name=image_name,
                image_url=image,
                source_uri=vm_url or getattr(asset, "source_uri", ""),
                boot_source_format=boot_source_format,
            )
            if asset_created and asset and boot_mode and getattr(asset, "boot_mode", "") != boot_mode:
                asset.boot_mode = boot_mode
                asset.save(update_fields=["boot_mode"])
            code, msg_show, new_service = app_service.create_vm_run_app(
                self.response_region, self.tenant, self.user, service_cname,  # type: ignore[arg-type]
                k8s_component_name, image, arch, event_id, vm_url)
            if code != 200:
                transaction.set_rollback(True)
                enterprise_first_deploy_service.safe_mark_failure(
                    tracker,
                    reason=msg_show,
                    failure_stage=enterprise_first_deploy_service.FAILURE_STAGE_PREFLIGHT)
                return Response(general_message(code, "service create fail", msg_show), status=code)
            new_service = cast(TenantServiceInfo, new_service)
            builder_runtime_image = ""
            if boot_source_format in VM_BUILDER_REQUIRED_DISK_FORMATS and not (vm_url or event_id or qualified_disk_media):
                raise ValueError("VM disk source requires validated publication")
            # Media inference retains the inner format; transport still selects the import path.
            source_path = unquote(urlsplit(vm_url or event_id or "").path).lower()
            wrapped_source = source_path.endswith(tuple("." + suffix for suffix in VM_SOURCE_WRAPPER_FORMATS))
            if ((vm_url or event_id) and boot_source_format in VM_PLAIN_DISK_FORMATS and not wrapped_source):
                # All new plain disks bind to the server-owned Builder target, even
                # when disk bytes were renamed as IMG/QCOW2. Wrapper/ISO and
                # old no-build RAW/QCOW2 assets retain their existing paths.
                # Each service owns its target; never overwrite another VM OCI.
                image = vms._build_vm_runtime_image_name(self.tenant, "vm-" + new_service.service_id)
                new_service.image = image
                new_service.save(update_fields=["image"])
                builder_runtime_image = image
                if asset_created:
                    vms.bind_vm_builder_runtime_asset(asset, image, boot_source_format, vm_url
                                                      or getattr(asset, "source_uri", ""))
            runtime_disk_layout = restore_plan.get("disk_layout") if restore_plan else None
            if not runtime_disk_layout:
                runtime_disk_layout = vms.build_initial_vm_disk_layout(
                    boot_source_format=boot_source_format,
                    asset=asset,
                    restore_plan=restore_plan
                )
            # The VM component is only persisted in console at this point.
            # Region-side service registration happens later and will sync these attrs.
            vms.save_vm_runtime_config(
                self.tenant.tenant_id,
                new_service.service_id,  # type: ignore[union-attr] # NOTE: create_vm_run_app may return None
                {
                    **runtime_config,
                    "asset_id": asset_id,
                    "disk_layout": runtime_disk_layout or [],
                    "boot_mode": boot_mode,
                    "boot_source_format": boot_source_format,
                    "os_name": guest_os_name
                })
            disk_imports = self.resolve_disk_imports(
                asset=asset,
                restore_plan=restore_plan,
                image_name=image_name,
                image_url=image,
                source_uri=vm_url or getattr(asset, "source_uri", ""),
                boot_source_format=boot_source_format,
                builder_runtime_image=builder_runtime_image,
                region_name=self.response_region,
                tenant_name=self.tenant.tenant_name,
            )
            if qualified_disk_media:
                root_import = self.find_root_disk_import({"disk_imports": disk_imports})
                if (not root_import or root_import.get("source_type") != "registry" or root_import.get("image_url") != image
                        or root_import.get("format") != boot_source_format):
                    raise ValueError("VM artifact changed during creation")
            logger.info(
                "vm create resolved source: tenant=%s service=%s source_type=%s "
                "asset_id=%s boot_source_format=%s image=%s vm_url=%s disk_import_count=%s",
                getattr(self.tenant, "tenant_name", ""),
                service_cname,
                source_type or getattr(asset, "source_type", ""),
                asset_id,
                boot_source_format,
                image,
                vm_url,
                len(disk_imports),
            )
            if disk_imports:
                vms.save_vm_disk_imports(
                    self.tenant.tenant_id,
                    new_service.service_id,  # type: ignore[union-attr]
                    disk_imports
                )
            code, msg_show = group_service.add_service_to_group(self.tenant, self.response_region, group_id,
                                                                new_service.service_id)  # type: ignore[union-attr]
            needs_ssh_port = bool(ssh_public_key or login_password_hash)
            if code != 200 and needs_ssh_port:
                transaction.set_rollback(True)
                enterprise_first_deploy_service.safe_mark_failure(
                    tracker,
                    reason="VM SSH internal port could not be registered",
                    failure_stage=enterprise_first_deploy_service.FAILURE_STAGE_PREFLIGHT)
                return Response(general_message(400, "vm ssh port registration failed", "无法配置集群内 SSH 端口，请重试创建"),
                                status=400)
            if code != 200:
                logger.debug("service.create", msg_show)
            if needs_ssh_port:
                port_code, _, _ = port_service.add_service_port(
                    self.tenant,
                    new_service,  # type: ignore[arg-type]
                    22,
                    protocol="tcp",
                    is_inner_service=True,
                    is_outer_service=False,
                    user_name=self.user.nick_name or "",
                )
                if port_code != 200:
                    transaction.set_rollback(True)
                    enterprise_first_deploy_service.safe_mark_failure(
                        tracker,
                        reason="VM SSH internal port could not be registered",
                        failure_stage=enterprise_first_deploy_service.FAILURE_STAGE_PREFLIGHT)
                    return Response(
                        general_message(port_code, "vm ssh port registration failed", "无法配置集群内 SSH 端口，请重试创建"),
                        status=port_code)
            result = general_message(200, "success", "创建成功", bean=new_service.to_dict())  # type: ignore[union-attr]
            enterprise_first_deploy_service.safe_bind_events(
                tracker,
                [],
                service_ids=[new_service.service_id],  # type: ignore[union-attr]
                service_aliases=[new_service.service_alias])  # type: ignore[union-attr]
        except ResourceNotEnoughException as re:
            transaction.set_rollback(True)
            enterprise_first_deploy_service.safe_mark_failure(
                tracker,
                reason=getattr(re, "msg", str(re)),
                failure_stage=enterprise_first_deploy_service.FAILURE_STAGE_PREFLIGHT)
            raise re
        except ServiceHandleException as err:
            transaction.set_rollback(True)
            enterprise_first_deploy_service.safe_mark_failure(
                tracker,
                reason=getattr(err, "msg", str(err)),
                failure_stage=enterprise_first_deploy_service.FAILURE_STAGE_PREFLIGHT)
            return Response(general_message(err.status_code, err.msg, err.msg_show), status=err.status_code)
        except ValueError as err:
            transaction.set_rollback(True)
            enterprise_first_deploy_service.safe_mark_failure(
                tracker,
                reason=str(err),
                failure_stage=enterprise_first_deploy_service.FAILURE_STAGE_PREFLIGHT)
            return Response(general_message(400, "invalid vm runtime config", str(err)), status=400)
        except Exception as err:
            enterprise_first_deploy_service.safe_mark_failure(
                tracker,
                reason=str(err),
                failure_stage=enterprise_first_deploy_service.FAILURE_STAGE_PREFLIGHT)
            raise
        return Response(result, status=result["code"])

    @staticmethod
    def find_root_disk_import(restore_plan: Optional[dict]) -> Optional[dict]:
        for disk in (restore_plan or {}).get("disk_imports", []) or []:
            if (disk.get("volume_name") or "") == "disk":
                return disk
        return None

    @staticmethod
    def resolve_disk_imports(asset: Any = None,
                             restore_plan: Optional[dict] = None,
                             image_name: str = "",
                             image_url: str = "",
                             source_uri: str = "",
                             boot_source_format: str = "",
                             builder_runtime_image: str = "",
                             region_name: Optional[str] = None,
                             tenant_name: Optional[str] = None) -> List:
        if restore_plan:
            return list(restore_plan.get("disk_imports") or [])
        return vms.build_vm_create_disk_imports(
            asset=asset,
            image_name=image_name,
            image_url=image_url,
            source_uri=source_uri,
            boot_source_format=boot_source_format,
            builder_runtime_image=builder_runtime_image,
            region_name=region_name,
            tenant_name=tenant_name,
        )
