# -*- coding: utf-8 -*-
import copy
import hashlib
import json
import logging
import time
from typing import Any, Dict, List, Optional, Tuple, Union

from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import QuerySet

from console.utils.vm_restore_attributes import public_vm_attributes
from console.enum.app import GovernanceModeEnum
from console.models.main import (
    RainbondCenterAppVersion,
    AppUpgradeSnapshot,
    AppUpgradeRecord,
    RegionConfig,
    UpgradeStatus,
    AppUpgradeRecordType,
)
from console.exception.main import ServiceHandleException
from console.repositories.app_snapshot import app_snapshot_repo
from console.repositories.app_version_repo import app_version_template_relation_repo
from console.repositories.market_app_repo import rainbond_app_repo
from console.repositories.share_repo import share_repo
from console.services.group_service import group_service
from console.services.market_app.enum import ActionType
from console.services.market_app.new_app import NewApp
from console.services.backup_service import groupapp_backup_service
from console.services.market_app.app_restore import AppRestore
from console.services.share_services import share_service
from console.services.upgrade_services import upgrade_service
from console.services.market_app.component import Component
from django.db import transaction
from www.apiclient.regionapi import RegionInvokeApi
from www.models.main import (
    make_uuid,
    ServiceGroup,
    TenantServiceGroup,
    ServiceGroupRelation,
    Tenants,
    Users,
)

logger = logging.getLogger("default")
region_api = RegionInvokeApi()


class AppVersionRollbackRestore(AppRestore):

    def __init__(
            self,
            tenant: Tenants,
            region: RegionConfig,
            user: Users,
            app: ServiceGroup,
            component_group: TenantServiceGroup,
            app_upgrade_record: AppUpgradeRecord,
            current_version: str,
            target_version: str,
            changed_component_identities: Optional[set] = None,
            restored_component_identities: Optional[set] = None,
            target_template: Optional[dict] = None) -> None:
        self.current_snapshot_version = current_version
        self.target_snapshot_version = target_version
        self.changed_component_identities = changed_component_identities or set()
        self.restored_component_identities = restored_component_identities or set()
        self.target_template = target_template
        self.snapshot_build_versions: Optional[Dict[str, str]] = None
        self.snapshot_unversioned_components: set = set()
        super(AppVersionRollbackRestore, self).__init__(tenant, region, user, app, component_group, app_upgrade_record)

    def _create_component(self, snap: dict, now_volumes: dict) -> Component:
        component = super(AppVersionRollbackRestore, self)._create_component(snap, now_volumes)
        if component.action_type in (None, "", "nothing"):
            component.action_type = ActionType.NOTHING.value
        return component

    def create_rollback_record(self) -> None:
        rollback_record = self.upgrade_record.to_dict()
        rollback_record.pop("ID")
        rollback_record.pop("can_rollback", None)
        rollback_record.pop("is_finished", None)
        rollback_record["status"] = UpgradeStatus.ROLLING.value
        rollback_record["record_type"] = AppUpgradeRecordType.ROLLBACK.value
        rollback_record["parent_id"] = 0
        rollback_record["version"] = self.target_snapshot_version
        rollback_record["old_version"] = self.current_snapshot_version
        # NOTE: parent AppRestore.__init__ sets self.rollback_record = None, so mypy
        # infers the attr as None; this reassignment to AppUpgradeRecord is intended.
        self.rollback_record = AppUpgradeRecord.objects.create(**rollback_record)  # type: ignore[assignment]

    def _get_snapshot(self) -> Any:
        # NOTE: AppUpgradeRecord.snapshot_id is Optional; get_by_snapshot_id expects str.
        # Rollback records always carry a snapshot_id here, so this is invariant-safe.
        snap = app_snapshot_repo.get_by_snapshot_id(self.upgrade_record.snapshot_id)  # type: ignore[arg-type]
        snapshot = json.loads(snap.snapshot)
        target_template = getattr(self, "target_template", None)
        if target_template is not None:
            self._bind_snapshot_build_versions(snapshot, target_template)
        return snapshot

    def _bind_snapshot_build_versions(self, snapshot: dict, target_template: dict) -> None:
        templates = target_template.get("apps") or []
        if not isinstance(templates, list) or any(not isinstance(item, dict) for item in templates):
            raise ServiceHandleException(
                "snapshot build version missing", "快照缺少组件的有效构建版本，无法安全回滚", status_code=409)
        versions = {}
        unversioned = set()
        for snap in snapshot["components"]:
            base = snap.get("service_base") or {}
            component_id = snap.get("component_id") or base.get("service_id")
            if snap.get("component_id") and base.get("service_id") and snap["component_id"] != base["service_id"]:
                raise ServiceHandleException(
                    "snapshot build version missing", "快照缺少组件的有效构建版本，无法安全回滚", status_code=409)
            if base.get("service_source") == "third_party":
                unversioned.add(component_id)
                continue
            matches = [item for item in templates if item.get("service_id") == component_id
                       or (not item.get("service_id") and item.get("service_key") == component_id)]
            if not matches and base.get("service_alias"):
                matches = [item for item in templates if not item.get("service_id")
                           and item.get("service_alias") == base["service_alias"]]
            version = matches[0].get("deploy_version") if len(matches) == 1 else None
            if not component_id or not isinstance(version, str) or not version.strip():
                raise ServiceHandleException(
                    "snapshot build version missing", "快照缺少组件的有效构建版本，无法安全回滚", status_code=409)
            versions[component_id] = version
        self.snapshot_build_versions = versions
        self.snapshot_unversioned_components = unversioned

    def _generate_upgrades(self) -> List[Any]:
        upgrades = super(AppVersionRollbackRestore, self)._generate_upgrades()
        versions = getattr(self, "snapshot_build_versions", None)
        if versions is not None:
            for upgrade in upgrades:
                component_id = upgrade["service_id"]
                version = versions.get(component_id)
                if version:
                    upgrade["upgrade_version"] = version
                elif component_id not in self.snapshot_unversioned_components:
                    raise ServiceHandleException(
                        "snapshot build version missing", "快照缺少组件的有效构建版本，无法安全回滚", status_code=409)
        return upgrades

    def _build_service_group_relation(self, component_id: str) -> ServiceGroupRelation:
        return ServiceGroupRelation(
            service_id=component_id,
            group_id=self.app.ID,
            tenant_id=self.tenant.tenant_id,
            region_name=self.region_name,
        )

    def _restore_source_groups(self) -> None:
        for group in self.snapshot.get("component_groups") or []:
            TenantServiceGroup.objects.filter(
                ID=group["ID"], tenant_id=self.tenant.tenant_id, region_name=self.region_name,
                service_group_id=self.app.ID, group_key=group["group_key"]
            ).update(group_version=group["group_version"])

    @transaction.atomic
    def _save_new_app(self) -> None:
        super(AppVersionRollbackRestore, self)._save_new_app()
        self._restore_source_groups()

    @staticmethod
    def _snapshot_component_identity(snap: dict) -> Any:
        service_base = snap.get("service_base") or {}
        return (
            service_base.get("service_alias") or
            service_base.get("service_cname") or
            snap.get("component_id") or
            service_base.get("service_id")
        )

    def _create_new_app(self) -> NewApp:
        current_components = self.original_app.components()
        current_component_ids = {component.component.component_id for component in current_components}
        now_volumes = {}
        for current_component in current_components:
            volumes = []
            for volume in current_component.volumes:
                if volume.volume_type != "config-file":
                    volumes.append(volume)
            now_volumes[current_component.component.service_id] = volumes

        new_components = []
        update_components = []
        for snap in self.snapshot["components"]:
            component = self._create_component(snap, now_volumes)
            component_id = component.component.component_id
            component_identity = self._snapshot_component_identity(snap)
            if component_id in current_component_ids:
                if getattr(self, "snapshot_build_versions", None) is not None:
                    component.action_type = (ActionType.UPDATE.value if component_identity in self.changed_component_identities
                                             else ActionType.NOTHING.value)
                elif (component_identity in self.changed_component_identities
                      and component.action_type == ActionType.NOTHING.value):
                    component.action_type = ActionType.UPDATE.value
                update_components.append(component)
                continue
            component.service_group_rel = self._build_service_group_relation(component_id)
            new_components.append(component)

        component_ids = [component.component.component_id for component in new_components + update_components]

        new_deps = self._create_component_deps(component_ids)
        component_deps = self.ensure_component_deps(new_deps)

        new_volume_deps = self._create_volume_deps(component_ids)
        volume_deps = self.ensure_volume_deps(new_volume_deps)

        plugins = self.list_original_plugins()

        return NewApp(
            tenant=self.tenant,
            region_name=self.region_name,
            app=self.app,
            component_group=self._create_component_group(),
            new_components=new_components,
            update_components=update_components,
            component_deps=component_deps,
            volume_deps=volume_deps,
            plugins=plugins,
            plugin_deps=self._create_plugins_deps(),
            plugin_configs=self._create_plugins_configs(),
            config_groups=self.original_app.config_groups,
            config_group_components=self.original_app.config_group_components,
            config_group_items=self.original_app.config_group_items,
        )


class AppVersionService(object):
    HIDDEN_TEMPLATE_SOURCE = "local"
    HIDDEN_TEMPLATE_SCOPE = "team"
    SNAPSHOT_TEMPLATE_TYPE = "application_version"
    VM_SNAPSHOT_ROLLBACK_UNSUPPORTED_REASON = "携带虚拟机类型的模板快照不支持回滚升级"
    TRACKED_COMPONENT_FIELDS = (
        ("service_env_map_list", "环境变量"),
        ("service_connect_info_map_list", "连接信息"),
        ("port_map_list", "端口"),
        ("service_volume_map_list", "存储卷"),
        ("probes", "探针"),
    )
    OTHER_COMPONENT_FIELD_LABELS = {
        "deploy_version": "构建版本",
        "service_related_plugin_config": "插件配置",
        "dep_service_map_list": "依赖组件",
        "mnt_relation_list": "依赖存储",
        "component_graphs": "监控图表",
        "component_monitors": "监控指标",
        "component_k8s_attributes": "K8s 属性",
        "extend_method_map": "伸缩配置",
        "labels": "标签",
        "cmd": "启动命令",
        "image": "镜像",
        "service_source": "组件来源",
        "k8s_component_name": "K8s 组件名",
        "version": "组件版本",
    }

    @staticmethod
    def _build_hidden_template_name(app: ServiceGroup) -> str:
        return app.group_name

    @classmethod
    def is_snapshot_version(cls, version_obj: Any) -> bool:
        return bool(version_obj and getattr(version_obj, "template_type", None) == cls.SNAPSHOT_TEMPLATE_TYPE)

    @staticmethod
    def _build_hidden_template_id_by_app_id(app_id: str) -> str:
        return hashlib.md5("app-version:{0}".format(app_id).encode("utf-8")).hexdigest()

    @staticmethod
    def _build_collision_safe_hidden_template_id(app_id: Any, index: Optional[int] = 0) -> str:
        seed = "app-version-hidden:{0}".format(app_id)
        if index:
            seed = "app-version-hidden:{0}:{1}".format(app_id, index)
        return hashlib.md5(seed.encode("utf-8")).hexdigest()

    @classmethod
    def _build_hidden_template_id(cls, app: ServiceGroup) -> str:
        # NOTE: ServiceGroup.ID is an int AutoField; downstream id params are typed str.
        # The value is formatted/used as an identifier, so int is accepted at runtime.
        return cls._build_hidden_template_id_by_app_id(app.ID)  # type: ignore[arg-type]

    def _is_hidden_template_app(self, app: Any, source_app_id: Any) -> bool:
        if not app:
            return False
        return bool(
            getattr(app, "source", None) == self.HIDDEN_TEMPLATE_SOURCE
            and getattr(app, "scope", None) == self.HIDDEN_TEMPLATE_SCOPE
            and getattr(app, "is_ingerit", True) is False
            and getattr(app, "describe", "") == "App version template for app {0}".format(source_app_id)
        )

    def _resolve_hidden_template_app(self, app: ServiceGroup) -> Tuple[Any, Any]:
        hidden_app_id = self._build_hidden_template_id(app)
        hidden_app = rainbond_app_repo.get_rainbond_app_by_app_id(hidden_app_id)
        if not hidden_app or self._is_hidden_template_app(hidden_app, app.ID):
            return hidden_app_id, hidden_app

        logger.warning(
            "hidden app template id collision detected: source_app_id=%s hidden_app_id=%s existing_source=%s",
            app.ID,
            hidden_app_id,
            getattr(hidden_app, "source", ""),
        )
        for index in range(0, 100):
            candidate_id = self._build_collision_safe_hidden_template_id(app.ID, index or None)
            candidate_app = rainbond_app_repo.get_rainbond_app_by_app_id(candidate_id)
            if not candidate_app or self._is_hidden_template_app(candidate_app, app.ID):
                return candidate_id, candidate_app
        raise ServiceHandleException(msg="hidden template id collision", msg_show="应用版本模板 ID 冲突", status_code=500)

    @staticmethod
    def _public_template_attributes(app_template: dict) -> dict:
        template = copy.deepcopy(app_template)
        for section in ("apps", "plugins"):
            for component in template.get(section, []):
                if "component_k8s_attributes" in component:
                    component["component_k8s_attributes"] = public_vm_attributes(component["component_k8s_attributes"])
        return template

    def _public_component_map(self, app_template: dict) -> dict:
        return self._component_map(self._public_template_attributes(app_template))

    @staticmethod
    def _normalize_template_image(item: dict) -> dict:
        data = dict(item or {})
        if "component_k8s_attributes" in data:
            data["component_k8s_attributes"] = public_vm_attributes(data["component_k8s_attributes"])
        if not data.get("share_image") and data.get("image"):
            data["share_image"] = data["image"]
        return data

    @classmethod
    def _normalize_template_images(cls, app_template: dict) -> dict:
        template = copy.deepcopy(app_template or {})
        template["apps"] = [cls._normalize_template_image(component) for component in template.get("apps", [])]
        template["plugins"] = [cls._normalize_template_image(plugin) for plugin in template.get("plugins", [])]
        return template

    @staticmethod
    def _rewrite_component_image_to_upstream(component: dict, image_overrides: Optional[Dict[str, str]] = None) -> dict:
        data = dict(component)
        if "component_k8s_attributes" in data:
            data["component_k8s_attributes"] = public_vm_attributes(data["component_k8s_attributes"])
        cname = data.get("service_cname", "")
        upstream = (image_overrides or {}).get(cname) or data.get("image", "")
        if not upstream:
            return data
        data["share_image"] = upstream
        data["service_image"] = {"image_url": upstream}
        k8s_attrs = data.get("component_k8s_attributes") or []
        data["component_k8s_attributes"] = [
            attr for attr in k8s_attrs
            if attr.get("name") != "affinity" or "kubernetes.io/arch" not in (attr.get("attribute_value") or "")
        ]
        return data

    @classmethod
    def _rewrite_template_images_to_upstream(cls, app_template: dict,
                                             image_overrides: Optional[Dict[str, str]] = None) -> dict:
        template = copy.deepcopy(app_template or {})
        template["apps"] = [
            cls._rewrite_component_image_to_upstream(c, image_overrides)
            for c in template.get("apps", [])
        ]
        template["plugins"] = [
            cls._rewrite_component_image_to_upstream(p, image_overrides)
            for p in template.get("plugins", [])
        ]
        return template

    def rewrite_snapshot_images_to_upstream(
            self, app_id: str, version_id: str,
            image_overrides: Optional[Dict[str, str]] = None) -> dict:
        relation, _ = self.get_hidden_template(app_id)
        if not relation:
            raise ServiceHandleException(msg="hidden template not found", msg_show="应用版本模板不存在", status_code=404)
        version_obj = RainbondCenterAppVersion.objects.filter(
            ID=version_id, app_id=relation.app_model_id).first()
        if not version_obj:
            raise ServiceHandleException(msg="snapshot version not found", msg_show="快照版本不存在", status_code=404)
        app_template = json.loads(version_obj.app_template)
        rewritten = self._rewrite_template_images_to_upstream(app_template, image_overrides)
        version_obj.app_template = json.dumps(rewritten)
        version_obj.save(update_fields=["app_template"])
        rewrite_summary = []
        for component in rewritten.get("apps", []):
            rewrite_summary.append({
                "component": component.get("service_cname", ""),
                "upstream_image": component.get("share_image", ""),
            })
        return {
            "version_id": version_id,
            "components_rewritten": len(rewrite_summary),
            "details": rewrite_summary,
        }

    @classmethod
    def _is_vm_template_component(cls, component: Any) -> bool:
        if not isinstance(component, dict):
            return False
        return bool(
            component.get("vm")
            or component.get("extend_method") == "vm"
            or component.get("service_source") == "vm_run"
        )

    @classmethod
    def _template_has_vm_component(cls, app_template: Optional[dict]) -> bool:
        return any(cls._is_vm_template_component(component) for component in (app_template or {}).get("apps", []))

    def _rollback_support_info(self, app_template: dict) -> dict:
        if self._template_has_vm_component(app_template):
            return {
                "can_rollback": False,
                "rollback_disabled_reason": self.VM_SNAPSHOT_ROLLBACK_UNSUPPORTED_REASON,
            }
        return {
            "can_rollback": True,
            "rollback_disabled_reason": "",
        }

    @staticmethod
    def _split_version(version: Optional[str]) -> List[int]:
        if not version:
            return [1, 0, 0]
        parts = str(version).split(".")
        if len(parts) != 3 or any(not p.isdigit() for p in parts):
            return [1, 0, 0]
        return [int(p) for p in parts]

    def _next_version(self, latest_version: Optional[str]) -> str:
        major, minor, patch = self._split_version(latest_version)
        return "{0}.{1}.{2}".format(major, minor, patch + 1)

    def get_relation(self, app_id: str) -> Any:
        return app_version_template_relation_repo.get_by_group_id(app_id)

    def get_hidden_template(self, app_id: str) -> Tuple[Any, Any]:
        relation = self.get_relation(app_id)
        if not relation:
            return None, None
        return relation, rainbond_app_repo.get_rainbond_app_by_app_id(relation.app_model_id)

    def _move_snapshot_versions_to_hidden_template(self, source_app_id: Any, target_app_id: Any,
                                                   app_id: Any) -> None:
        versions = RainbondCenterAppVersion.objects.filter(
            app_id=source_app_id,
            group_id=app_id,
            template_type=self.SNAPSHOT_TEMPLATE_TYPE,
        )
        for version in versions:
            version.app_id = target_app_id
            try:
                app_template = json.loads(version.app_template)
            except Exception:
                app_template = None
            if isinstance(app_template, dict):
                app_template["group_key"] = target_app_id
                version.app_template = json.dumps(app_template)
            version.save()

    def _repair_hidden_template_relation(self, relation: Any, hidden_app_id: Any, hidden_app_name: str,
                                         source_app_id: Any, app_id: Any) -> Any:
        if source_app_id != hidden_app_id:
            self._move_snapshot_versions_to_hidden_template(source_app_id, hidden_app_id, app_id)
        relation.app_model_id = hidden_app_id
        relation.app_model_name = hidden_app_name
        relation.template_type = self.SNAPSHOT_TEMPLATE_TYPE
        relation.save()
        return relation

    def get_or_create_hidden_template(self, tenant: Tenants, user: Users, app: ServiceGroup) -> Tuple[Any, Any]:
        # NOTE: ServiceGroup.ID is int AutoField; get_hidden_template expects a str id.
        relation, hidden_app = self.get_hidden_template(app.ID)  # type: ignore[arg-type]
        hidden_app_name = self._build_hidden_template_name(app)
        if relation and hidden_app and self._is_hidden_template_app(hidden_app, app.ID):  # type: ignore[arg-type]
            return relation, hidden_app

        hidden_app_id, hidden_app = self._resolve_hidden_template_app(app)

        if not hidden_app:
            hidden_app = rainbond_app_repo.add_basic_app_info(
                app_id=hidden_app_id,
                app_name=hidden_app_name,
                create_user=user.user_id,
                create_team=tenant.tenant_name,
                source=self.HIDDEN_TEMPLATE_SOURCE,
                dev_status="",
                scope=self.HIDDEN_TEMPLATE_SCOPE,
                describe="App version template for app {0}".format(app.ID),
                is_ingerit=False,
                enterprise_id=tenant.enterprise_id,
                install_number=0,
                is_official=False,
                details="",
                arch="amd64",
                is_version=True,
            )
        elif hidden_app.app_name != hidden_app_name:
            hidden_app.app_name = hidden_app_name
            hidden_app.save()

        if relation:
            relation = self._repair_hidden_template_relation(
                relation, hidden_app_id, hidden_app_name, relation.app_model_id, app.ID
            )
            return relation, hidden_app

        relation = app_version_template_relation_repo.get_or_create(
            app.ID,  # type: ignore[arg-type]  # NOTE: int AutoField id vs str param
            defaults={
                "tenant_id": tenant.tenant_id,
                "app_model_id": hidden_app_id,
                "app_model_name": hidden_app_name,
                "template_type": self.SNAPSHOT_TEMPLATE_TYPE,
            },
        )
        return relation, hidden_app

    @transaction.atomic
    def delete_hidden_template(self, app_id: str) -> None:
        relation, _ = self.get_hidden_template(app_id)
        hidden_app_id = relation.app_model_id if relation else self._build_hidden_template_id_by_app_id(app_id)
        rainbond_app_repo.delete_app_version_by_id(hidden_app_id)
        rainbond_app_repo.delete_app_by_id(hidden_app_id)
        if relation:
            app_version_template_relation_repo.delete_by_group_id(app_id)

    def _build_app_template(self, tenant: Tenants, region: RegionConfig, user: Users, app: ServiceGroup,
                            hidden_app_id: str, version: str) -> dict:
        services = share_service.query_share_service_info(team=tenant, group_id=app.ID, scope="team")
        plugins = share_service.get_group_services_used_plugins(group_id=app.ID)
        plugins = share_service.get_plugins_group_items(plugins) if plugins else []
        return self._assemble_app_template(
            tenant,
            region,
            app,
            hidden_app_id,
            version,
            services,
            plugins,
            list(share_service.get_k8s_resources(app.ID)),
        )

    def _build_app_template_from_share_info(self, tenant: Tenants, region: RegionConfig, user: Users,
                                            app: ServiceGroup, hidden_app_id: str, version: str,
                                            share_info: dict) -> dict:
        services = share_service.query_share_service_info(
            team=tenant, group_id=app.ID, scope="team"
        )
        overrides = share_info.get("share_service_list")
        if overrides:
            services = self._apply_share_overrides(services, overrides)
            services = self._filter_selected_services(services, overrides)
        plugins = share_info.get("share_plugin_list") or share_service.get_group_services_used_plugins(group_id=app.ID)
        plugins = share_service.get_plugins_group_items(plugins) if plugins else []
        k8s_resources = share_info.get("share_k8s_resources")
        if k8s_resources is None:
            k8s_resources = list(share_service.get_k8s_resources(app.ID))
        return self._assemble_app_template(tenant, region, app, hidden_app_id, version, services, plugins, k8s_resources)

    @staticmethod
    def _apply_share_overrides(services: list, overrides: list) -> list:
        override_map = {}
        for item in overrides:
            key = item.get("service_key") or item.get("service_id", "")
            if key:
                override_map[key] = item
        result = []
        for svc in services:
            svc_key = svc.get("service_key", "")
            svc_id = svc.get("service_id", "")
            override = override_map.get(svc_key) or override_map.get(svc_id)
            if not override:
                result.append(svc)
                continue
            svc = dict(svc)
            override_envs = override.get("service_env_map_list")
            if override_envs is not None:
                env_map = {e.get("attr_name"): e for e in override_envs}
                merged = []
                for env in svc.get("service_env_map_list", []):
                    replacement = env_map.pop(env.get("attr_name"), None)
                    # Field-merge the override onto the original env so untouched
                    # fields (e.g. human-readable `name`, `is_change`) are preserved.
                    # A bare {attr_name, attr_value} override must not drop `name`,
                    # otherwise install bulk_create hits NOT NULL on the name column.
                    merged.append({**env, **replacement} if replacement else env)
                merged.extend(env_map.values())
                svc["service_env_map_list"] = merged
            override_conn = override.get("service_connect_info_map_list")
            if override_conn is not None:
                svc["service_connect_info_map_list"] = override_conn
            result.append(svc)
        return result

    @staticmethod
    def _filter_selected_services(services: list, overrides: list) -> list:
        # The UI publish flow marks every selected component with `need_share`,
        # so a share_service_list carrying that field is a component selection:
        # unlisted (or need_share=false) components are excluded from the
        # template. Override-only payloads (e.g. MCP env overrides) carry no
        # `need_share` and must keep the full component list.
        if not any("need_share" in item for item in overrides):
            return services
        selected_keys = set()
        for item in overrides:
            if not item.get("need_share"):
                continue
            for key in (item.get("service_key"), item.get("service_id")):
                if key:
                    selected_keys.add(key)
        selected = [
            svc for svc in services
            if svc.get("service_key") in selected_keys or svc.get("service_id") in selected_keys
        ]
        if not selected or len(selected) == len(services):
            return services
        excluded_uuids = ({svc.get("service_share_uuid") for svc in services}
                          - {svc.get("service_share_uuid") for svc in selected})
        result = []
        for svc in selected:
            svc = dict(svc)
            svc["dep_service_map_list"] = [
                dep for dep in svc.get("dep_service_map_list", [])
                if dep.get("dep_service_key") not in excluded_uuids
            ]
            svc["mnt_relation_list"] = [
                mnt for mnt in svc.get("mnt_relation_list", [])
                if mnt.get("service_share_uuid") not in excluded_uuids
            ]
            result.append(svc)
        return result

    def _assemble_app_template(self, tenant: Tenants, region: RegionConfig, app: ServiceGroup, hidden_app_id: str,
                               version: str, services: list, plugins: list, k8s_resources: Any) -> dict:
        services = self._hydrate_snapshot_delivery_info(tenant, services)
        service_ids_keys_map = {svc["service_id"]: svc["service_key"] for svc in services}
        app_template = {
            "template_version": "v2",
            "group_key": hidden_app_id,
            "group_name": app.group_name,
            "group_version": version,
            "group_dev_status": "",
            "governance_mode": app.governance_mode if app.governance_mode else GovernanceModeEnum.BUILD_IN_SERVICE_MESH.name,
            "k8s_resources": k8s_resources,
            "app_config_groups": share_service.config_groups(region.region_name, service_ids_keys_map),
            "ingress_http_routes": share_service._list_http_ingresses(tenant, service_ids_keys_map),
            "plugins": plugins,
            "apps": services,
        }
        app_arch = [svc.get("arch", "amd64") for svc in services if svc.get("arch")]
        app_arch = sorted(list(set(app_arch))) if app_arch else ["amd64"]
        app_template["arch"] = "&".join(app_arch)
        return self._normalize_template_images(app_template)

    @staticmethod
    def _build_snapshot_image_info(delivered_path: str) -> dict:
        return {"image_url": delivered_path}

    def _hydrate_snapshot_delivery_info(self, tenant: Tenants, services: list) -> list:
        hydrated = []
        for service in services or []:
            current = copy.deepcopy(service)
            delivered_type, delivered_path = self._get_snapshot_delivery_artifact(tenant, current)
            if delivered_type == "image" and delivered_path:
                current["service_image"] = self._build_snapshot_image_info(delivered_path)
                current["share_image"] = delivered_path
                current["share_type"] = "image"
                current.pop("service_slug", None)
                current.pop("share_slug_path", None)
            elif delivered_type == "slug" and delivered_path:
                slug_info = copy.deepcopy(current.get("service_slug") or {})
                slug_info["slug_path"] = delivered_path
                current["service_slug"] = slug_info
                current["share_slug_path"] = delivered_path
                current["share_type"] = "slug"
                current.pop("service_image", None)
                current.pop("share_image", None)
            hydrated.append(current)
        return hydrated

    def _get_snapshot_delivery_artifact(self, tenant: Tenants, service: dict) -> Tuple[Any, Any]:
        region_name = service.get("service_region")
        service_alias = service.get("service_alias")
        deploy_version = service.get("deploy_version")
        if not region_name or not service_alias:
            return None, None
        try:
            body = region_api.get_service_build_versions(region_name, tenant.tenant_name, service_alias)
        except Exception as e:
            logger.warning("failed to query build versions for snapshot service %s: %s", service.get("service_id"), e)
            return None, None

        # NOTE: region_api.get_service_build_versions returns Optional[dict]; on a
        # None body this .get would raise AttributeError (potential latent None-bug).
        bean = body.get("bean") or {}  # type: ignore[union-attr]
        versions = bean.get("list") or []
        current_version = deploy_version or bean.get("deploy_version")
        if not current_version:
            return None, None

        for item in versions:
            if item.get("build_version") != current_version:
                continue
            if item.get("final_status") != "success":
                return None, None
            delivered_type = item.get("delivered_type")
            delivered_path = item.get("delivered_path") or item.get("image_name")
            return delivered_type, delivered_path
        return None, None

    @classmethod
    def _strip_runtime_fields(cls, value: Any) -> Any:
        ignored = {"ID", "create_time", "update_time", "upgrade_time", "is_change"}
        if isinstance(value, dict):
            data = {}
            for key, item in value.items():
                if key in ignored:
                    continue
                data[key] = cls._strip_runtime_fields(item)
            return data
        if isinstance(value, list):
            stripped = [cls._strip_runtime_fields(item) for item in value]
            return sorted(stripped, key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False))
        return value

    def _normalize_template(self, app_template: dict) -> Any:
        normalized = copy.deepcopy(app_template)
        normalized.pop("group_version", None)
        normalized.pop("update_time", None)
        normalized.pop("snapshot_id", None)
        return self._strip_runtime_fields(normalized)

    def _content_hash(self, app_template: dict) -> str:
        normalized = self._normalize_template(app_template)
        payload = json.dumps(normalized, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _build_rollback_component_plan(self, current_template: dict, target_template: dict) -> dict:
        current_map = self._component_map(current_template)
        target_map = self._component_map(target_template)
        changed = {
            name for name in current_map.keys()
            if name in target_map and current_map[name] != target_map[name]
        }
        restored = {
            name for name in target_map.keys()
            if name not in current_map
        }
        return {
            "changed": changed,
            "restored": restored,
        }

    def _component_map(self, app_template: dict) -> dict:
        apps = app_template.get("apps", [])
        result = {}
        for app in apps:
            identity = app.get("service_alias") or app.get("service_cname") or app.get("service_id")
            if not identity:
                continue
            result[identity] = self._strip_runtime_fields(copy.deepcopy(app))
        return result

    def _summarize_diff(self, current_template: dict, target_template: dict) -> dict:
        current_map = self._public_component_map(current_template)
        target_map = self._public_component_map(target_template)
        added = [name for name in current_map.keys() if name not in target_map]
        removed = [name for name in target_map.keys() if name not in current_map]
        updated = [
            name for name in current_map.keys()
            if name in target_map and current_map[name] != target_map[name]
        ]
        return {
            "has_changes": bool(added or removed or updated),
            "added_count": len(added),
            "removed_count": len(removed),
            "updated_count": len(updated),
            "added_components": added,
            "removed_components": removed,
            "updated_components": updated,
        }

    @staticmethod
    def _empty_diff_summary() -> dict:
        return {
            "has_changes": False,
            "added_count": 0,
            "removed_count": 0,
            "updated_count": 0,
            "added_components": [],
            "removed_components": [],
            "updated_components": [],
        }

    @staticmethod
    def _empty_component_diff_details() -> dict:
        return {
            "added_components": [],
            "removed_components": [],
            "updated_components": [],
        }

    @staticmethod
    def _format_component_name(component: dict) -> str:
        return component.get("service_cname") or component.get("service_alias") or component.get("service_id") or "unknown"

    def _format_field_item_identity(self, field_key: str, item: dict) -> str:
        if field_key == "service_env_map_list":
            return item.get("attr_name") or "unknown"
        if field_key == "service_connect_info_map_list":
            return item.get("attr_name") or "unknown"
        if field_key == "port_map_list":
            return "{0}/{1}/{2}".format(
                item.get("container_port") or "",
                item.get("protocol") or "",
                item.get("port_alias") or "",
            )
        if field_key == "service_volume_map_list":
            return "{0}@{1}".format(item.get("volume_name") or "", item.get("volume_path") or "")
        if field_key == "probes":
            return item.get("probe_id") or "{0}:{1}:{2}:{3}".format(
                item.get("mode") or "",
                item.get("port") or "",
                item.get("path") or "",
                item.get("cmd") or "",
            )
        return json.dumps(item, sort_keys=True, ensure_ascii=False)

    def _field_item_map(self, field_key: str, items: Optional[list]) -> dict:
        result = {}
        for item in items or []:
            normalized = self._strip_runtime_fields(copy.deepcopy(item))
            identity = self._format_field_item_identity(field_key, normalized)
            result[identity] = normalized
        return result

    def _build_component_field_change(self, field_key: str, field_label: str, current_component: dict,
                                      previous_component: dict) -> Optional[dict]:
        current_map = self._field_item_map(field_key, current_component.get(field_key, []))
        previous_map = self._field_item_map(field_key, previous_component.get(field_key, []))
        added_keys = [key for key in current_map.keys() if key not in previous_map]
        removed_keys = [key for key in previous_map.keys() if key not in current_map]
        updated_keys = [
            key for key in current_map.keys()
            if key in previous_map and current_map[key] != previous_map[key]
        ]
        if not added_keys and not removed_keys and not updated_keys:
            return None
        return {
            "field_key": field_key,
            "field_label": field_label,
            "added": [{"identity": key, "item": current_map[key]} for key in added_keys],
            "removed": [{"identity": key, "item": previous_map[key]} for key in removed_keys],
            "updated": [{
                "identity": key,
                "before": previous_map[key],
                "after": current_map[key]
            } for key in updated_keys],
        }

    def _strip_tracked_component_fields(self, component: dict) -> Any:
        stripped = self._strip_runtime_fields(copy.deepcopy(component))
        for field_key, _ in self.TRACKED_COMPONENT_FIELDS:
            stripped.pop(field_key, None)
        return stripped

    def _build_component_other_changes(self, current_component: dict, previous_component: dict) -> list:
        current_component_base = self._strip_tracked_component_fields(current_component)
        previous_component_base = self._strip_tracked_component_fields(previous_component)
        changed_keys = sorted(set(current_component_base.keys()) | set(previous_component_base.keys()))
        other_changes = []
        for key in changed_keys:
            current_value = current_component_base.get(key)
            previous_value = previous_component_base.get(key)
            if current_value == previous_value:
                continue
            other_changes.append({
                "field_key": key,
                "field_label": self.OTHER_COMPONENT_FIELD_LABELS.get(key, key),
                "before": previous_value,
                "after": current_value,
            })
        return other_changes

    def _build_component_diff_details(self, current_template: dict, previous_template: dict) -> dict:
        current_map = self._public_component_map(current_template)
        previous_map = self._public_component_map(previous_template)
        added_components = [
            {"component_name": self._format_component_name(current_map[name])}
            for name in current_map.keys() if name not in previous_map
        ]
        removed_components = [
            {"component_name": self._format_component_name(previous_map[name])}
            for name in previous_map.keys() if name not in current_map
        ]
        updated_components = []
        for name in current_map.keys():
            if name not in previous_map or current_map[name] == previous_map[name]:
                continue
            current_component = current_map[name]
            previous_component = previous_map[name]
            field_changes = []
            for field_key, field_label in self.TRACKED_COMPONENT_FIELDS:
                field_change = self._build_component_field_change(
                    field_key, field_label, current_component, previous_component
                )
                if field_change:
                    field_changes.append(field_change)
            other_changes = self._build_component_other_changes(current_component, previous_component)
            has_other_changes = bool(other_changes)
            updated_components.append({
                "component_name": self._format_component_name(current_component),
                "field_changes": field_changes,
                "has_other_changes": has_other_changes,
                "other_changes": other_changes,
            })
        return {
            "added_components": added_components,
            "removed_components": removed_components,
            "updated_components": updated_components,
        }

    def _serialize_version(self, version_obj: RainbondCenterAppVersion,
                           previous_version: Optional[RainbondCenterAppVersion] = None) -> dict:
        app_template = json.loads(version_obj.app_template)
        diff_summary = None
        if previous_version:
            previous_template = json.loads(previous_version.app_template)
            diff_summary = self._summarize_diff(app_template, previous_template)
        result = {
            "version_id": version_obj.ID,
            "version": version_obj.version,
            "version_alias": version_obj.version_alias,
            "app_version_info": version_obj.app_version_info,
            "create_time": version_obj.create_time.strftime('%Y-%m-%d %H:%M:%S') if version_obj.create_time else None,
            "update_time": version_obj.update_time.strftime('%Y-%m-%d %H:%M:%S') if version_obj.update_time else None,
            "group_id": version_obj.group_id,
            "app_model_id": version_obj.app_id,
            "template_type": version_obj.template_type,
            "arch": version_obj.arch,
            "diff_summary": diff_summary or self._empty_diff_summary(),
            "component_names": list(dict.fromkeys(
                self._format_component_name(component) for component in app_template.get("apps", [])
                if self._format_component_name(component))),
        }
        result.update(self._rollback_support_info(app_template))
        return result

    def _list_snapshot_version_objects(self, app_model_id: str) -> List[RainbondCenterAppVersion]:
        return list(
            rainbond_app_repo.get_rainbond_app_versions(app_model_id).filter(
                template_type=self.SNAPSHOT_TEMPLATE_TYPE
            ).order_by("-create_time", "-ID")
        )

    @staticmethod
    def _latest_successful_rollback_record(app_id: str) -> Optional[AppUpgradeRecord]:
        return AppUpgradeRecord.objects.filter(
            group_id=app_id,
            upgrade_group_id=0,
            parent_id=0,
            record_type=AppUpgradeRecordType.ROLLBACK.value,
            status__in=[
                UpgradeStatus.ROLLBACK.value,
                UpgradeStatus.PARTIAL_ROLLBACK.value,
            ],
        ).order_by("-update_time").first()

    @staticmethod
    def _find_snapshot_version_by_version(versions: List[RainbondCenterAppVersion],
                                          version: str) -> Optional[RainbondCenterAppVersion]:
        if not version:
            return None
        for snapshot_version in versions:
            if str(snapshot_version.version) == str(version):
                return snapshot_version
        return None

    def _select_current_baseline_version(self, app_id: str, versions: List[RainbondCenterAppVersion]
                                         ) -> Optional[RainbondCenterAppVersion]:
        if not versions:
            return None
        latest_snapshot = versions[0]
        rollback_record = self._latest_successful_rollback_record(app_id)
        if not rollback_record or not rollback_record.update_time:
            return latest_snapshot
        latest_snapshot_time = latest_snapshot.create_time or latest_snapshot.update_time
        if latest_snapshot_time and rollback_record.update_time <= latest_snapshot_time:
            return latest_snapshot
        rollback_target = self._find_snapshot_version_by_version(versions, rollback_record.version)
        return rollback_target or latest_snapshot

    def _rollback_records_query(self, app_id: str) -> Optional[QuerySet]:
        relation, _ = self.get_hidden_template(app_id)
        if not relation:
            return None
        return AppUpgradeRecord.objects.filter(
            group_id=app_id,
            group_key=relation.app_model_id,
            record_type=AppUpgradeRecordType.ROLLBACK.value,
            parent_id=0,
        ).order_by("-create_time")

    def list_rollback_records(self, tenant_name: str, region_name: str, app_id: str) -> list:
        records = self._rollback_records_query(app_id)
        if records is None:
            return []
        records = list(records)
        for record in records:
            if not record.is_finished():
                upgrade_service.sync_record(tenant_name, region_name, record)
                break
        return [record.to_dict() for record in records]

    def get_rollback_record(self, tenant_name: str, region_name: str, app_id: str,
                            record_id: str) -> Optional[dict]:
        records = self._rollback_records_query(app_id)
        if records is None:
            return None
        record = records.filter(ID=record_id).first()
        if not record:
            return None
        if not record.is_finished():
            upgrade_service.sync_record(tenant_name, region_name, record)
        return upgrade_service.serialized_upgrade_record(record)

    def delete_rollback_record(self, app_id: str, record_id: str) -> bool:
        records = self._rollback_records_query(app_id)
        if records is None:
            raise ServiceHandleException("rollback record not found", "回滚记录不存在", status_code=404)
        record = records.filter(ID=record_id).first()
        if not record:
            raise ServiceHandleException("rollback record not found", "回滚记录不存在", status_code=404)
        if not record.is_finished():
            raise ServiceHandleException("rollback record is running", "进行中的回滚记录不允许删除", status_code=400)
        record.delete()
        return True

    def list_snapshot_versions(self, app_id: str) -> list:
        relation, _ = self.get_hidden_template(app_id)
        if not relation:
            return []
        versions = self._list_snapshot_version_objects(relation.app_model_id)
        result = []
        for index, version in enumerate(versions):
            previous_version = versions[index + 1] if index + 1 < len(versions) else None
            result.append(self._serialize_version(version, previous_version))
        return result

    def list_snapshot_versions_page(self, app_id: str, page: Union[str, int] = 1,
                                    page_size: Union[str, int] = 10) -> dict:
        try:
            page, page_size = int(page), int(page_size)
        except (TypeError, ValueError):
            raise ServiceHandleException("invalid pagination", "分页参数不正确", status_code=400)
        if page < 1 or page_size < 1 or page_size > 100:
            raise ServiceHandleException("invalid pagination", "分页参数不正确", status_code=400)
        relation, _ = self.get_hidden_template(app_id)
        versions = rainbond_app_repo.get_rainbond_app_versions(relation.app_model_id).filter(
            template_type=self.SNAPSHOT_TEMPLATE_TYPE).order_by("-create_time", "-ID") if relation else None
        total = versions.count() if versions is not None else 0
        page = min(page, max(1, (total + page_size - 1) // page_size))
        offset = (page - 1) * page_size
        # One lookahead preserves the previous-version diff at a page boundary.
        rows = list(versions[offset:offset + page_size + 1]) if versions is not None and total else []
        items = [self._serialize_version(version, rows[index + 1] if index + 1 < len(rows) else None)
                 for index, version in enumerate(rows[:page_size])]
        return {"list": items, "has_template": bool(relation), "total": total, "page": page,
                "page_size": page_size, "has_more": offset + len(items) < total}

    def get_overview(self, tenant: Tenants, region: RegionConfig, user: Users, app: ServiceGroup) -> dict:
        # NOTE: ServiceGroup.ID is int AutoField; these id params are typed str.
        relation, hidden_app = self.get_hidden_template(app.ID)  # type: ignore[arg-type]
        latest_publish = share_repo.get_last_shared_app_version_by_group_id(
            app.ID, tenant.tenant_name)  # type: ignore[arg-type]
        upgradeable_sources: List[Dict[str, Any]] = []
        source_template_count = TenantServiceGroup.objects.filter(
            tenant_id=tenant.tenant_id, region_name=region.region_name, service_group_id=app.ID).count()

        if not relation or not hidden_app:
            return {
                "has_template": False,
                "template_id": None,
                "current_version": None,
                "current_version_id": None,
                "latest_snapshot_version": None,
                "latest_snapshot_version_id": None,
                "latest_publish_time": latest_publish.create_time.strftime('%Y-%m-%d %H:%M:%S') if latest_publish else None,
                "snapshot_count": 0,
                "source_template_count": source_template_count,
                "upgradeable_sources": upgradeable_sources,
                "has_changes": False,
                "change_summary": {
                    "has_changes": False,
                    "added_count": 0,
                    "removed_count": 0,
                    "updated_count": 0,
                    "added_components": [],
                    "removed_components": [],
                    "updated_components": [],
                },
                "component_diff_details": self._empty_component_diff_details(),
            }

        versions = self._list_snapshot_version_objects(relation.app_model_id)
        latest_version = versions[0] if versions else None
        if not latest_version:
            return {
                "has_template": True,
                "template_id": relation.app_model_id,
                "current_version": None,
                "current_version_id": None,
                "latest_snapshot_version": None,
                "latest_snapshot_version_id": None,
                "latest_publish_time": latest_publish.create_time.strftime('%Y-%m-%d %H:%M:%S') if latest_publish else None,
                "snapshot_count": 0,
                "source_template_count": source_template_count,
                "upgradeable_sources": upgradeable_sources,
                "has_changes": False,
                "change_summary": {
                    "has_changes": False,
                    "added_count": 0,
                    "removed_count": 0,
                    "updated_count": 0,
                    "added_components": [],
                    "removed_components": [],
                    "updated_components": [],
                },
                "component_diff_details": self._empty_component_diff_details(),
            }

        # NOTE: app.ID is int AutoField vs str param; _select_current_baseline_version
        # only returns None when versions is empty, already handled above, so
        # baseline_version is non-None here (invariant).
        baseline_version = self._select_current_baseline_version(app.ID, versions)  # type: ignore[arg-type]
        current_template = self._build_app_template(
            tenant, region, user, app, relation.app_model_id,
            baseline_version.version  # type: ignore[union-attr]
        )
        snapshot_template = json.loads(baseline_version.app_template)  # type: ignore[union-attr]
        change_summary = self._summarize_diff(current_template, snapshot_template)
        component_diff_details = self._build_component_diff_details(current_template, snapshot_template)
        return {
            "has_template": True,
            "template_id": relation.app_model_id,
            # NOTE: baseline_version is non-None here (empty-versions case handled above).
            "current_version": baseline_version.version,  # type: ignore[union-attr]
            "current_version_id": baseline_version.ID,  # type: ignore[union-attr]
            "current_version_create_time": baseline_version.create_time.strftime('%Y-%m-%d %H:%M:%S')
            if baseline_version and baseline_version.create_time else None,
            "latest_snapshot_version": latest_version.version,
            "latest_snapshot_version_id": latest_version.ID,
            "latest_publish_time": latest_publish.create_time.strftime('%Y-%m-%d %H:%M:%S') if latest_publish else None,
            "snapshot_count": len(versions),
            "source_template_count": source_template_count,
            "upgradeable_sources": upgradeable_sources,
            "has_changes": change_summary["has_changes"],
            "change_summary": change_summary,
            "component_diff_details": component_diff_details,
        }

    @staticmethod
    def _acknowledge_manual_snapshot(app: ServiceGroup, app_template: dict, require_complete: bool) -> None:
        if require_complete:
            return
        captured = {item.get("service_id") for item in app_template.get("apps") or []
                    if isinstance(item, dict) and item.get("service_id")}
        if captured:
            from console.services.app_version_auto_snapshot import app_version_auto_snapshot_service
            app_version_auto_snapshot_service.acknowledge_manual_snapshot(app, captured)

    def create_snapshot(self, tenant: Tenants, region: RegionConfig, user: Users, app: ServiceGroup,
                        version: str = "", version_alias: str = "", app_version_info: str = "",
                        share_info: Optional[dict] = None, require_complete: bool = False) -> dict:
        from console.services.cleanup_coordination import protect_region_references
        with protect_region_references(region.region_name, tenant.tenant_name):
            ServiceGroup.objects.select_for_update().get(
                ID=app.ID, tenant_id=tenant.tenant_id, region_name=region.region_name)
            relation, hidden_app = self.get_or_create_hidden_template(tenant, user, app)
            latest_version = rainbond_app_repo.get_rainbond_app_versions(relation.app_model_id).filter(
                template_type=self.SNAPSHOT_TEMPLATE_TYPE
            ).order_by("-create_time").first()
            next_version = version or self._next_version(latest_version.version if latest_version else None)
            if rainbond_app_repo.get_app_version(relation.app_model_id, next_version):
                raise ServiceHandleException(msg="snapshot version exists", msg_show="版本号已存在", status_code=400)
            share_info = share_info or {}
            if (share_info.get("share_service_list") or share_info.get("share_plugin_list")
                    or share_info.get("share_k8s_resources")):
                app_template = self._build_app_template_from_share_info(
                    tenant, region, user, app, relation.app_model_id, next_version, share_info
                )
            else:
                app_template = self._build_app_template(tenant, region, user, app, relation.app_model_id, next_version)
            app_template["source_component_groups"] = self._snapshot_source_groups(tenant, app)
            if require_complete:
                expected = {service.service_id for service in group_service.get_group_services(str(app.ID))
                            if service.service_source not in ("third_party", "kubeblocks")}
                captured = {service.get("service_id") for service in app_template.get("apps") or []}
                if not expected or not expected.issubset(captured):
                    raise ServiceHandleException(
                        "snapshot components incomplete", "无法获取完整的已部署组件版本，请确认部署成功后重试", status_code=409)
            if latest_version:
                latest_template = json.loads(latest_version.app_template)
                change_summary = self._summarize_diff(app_template, latest_template)
                same_sources = latest_template.get("source_component_groups", []) == app_template["source_component_groups"]
                if not change_summary["has_changes"] and same_sources:
                    result = self._serialize_version(latest_version)
                    result["created"] = False
                    result["change_summary"] = change_summary
                    self._acknowledge_manual_snapshot(app, app_template, require_complete)
                    return result
            snapshot = self._take_restore_snapshot(tenant, app, next_version)
            app_template["snapshot_id"] = snapshot.snapshot_id if snapshot else None
            snapshot_version = RainbondCenterAppVersion.objects.create(
                # NOTE: Tenants.enterprise_id is Optional[str]; the model field is non-null.
                # Tenants always carry an enterprise_id in this flow (invariant).
                enterprise_id=tenant.enterprise_id,  # type: ignore[misc]
                app_id=relation.app_model_id,
                version=next_version,
                version_alias=version_alias or "",
                app_version_info=app_version_info or "",
                record_id=0,
                share_user=user.user_id,
                share_team=tenant.tenant_name,
                group_id=app.ID,
                dev_status="",
                source=self.HIDDEN_TEMPLATE_SOURCE,
                scope=self.HIDDEN_TEMPLATE_SCOPE,
                app_template=json.dumps(app_template, cls=DjangoJSONEncoder),
                template_version="v2",
                upgrade_time=str(time.time()),
                install_number=0,
                is_official=False,
                is_ingerit=False,
                is_complete=True,
                template_type=self.SNAPSHOT_TEMPLATE_TYPE,
                release_user_id=None,
                region_name=region.region_name,
                is_plugin=False,
                arch=app_template["arch"],
            )
            hidden_app.is_version = True
            hidden_app.arch = app_template["arch"]
            hidden_app.update_time = snapshot_version.update_time
            hidden_app.save()
            result = self._serialize_version(snapshot_version)
            result["created"] = True
            self._acknowledge_manual_snapshot(app, app_template, require_complete)
            return result

    @staticmethod
    def _snapshot_source_groups(tenant: Tenants, app: ServiceGroup) -> list:
        return list(TenantServiceGroup.objects.filter(
            tenant_id=tenant.tenant_id, service_group_id=app.ID, region_name=app.region_name
        ).order_by("ID").values("ID", "group_key", "group_version"))

    @transaction.atomic
    def _take_restore_snapshot(self, tenant: Tenants, app: ServiceGroup,
                               version: str) -> Optional[AppUpgradeSnapshot]:
        # NOTE: app.ID is int AutoField; get_group_services expects a str id.
        services = group_service.get_group_services(app.ID)  # type: ignore[arg-type]
        from www.models.main import TenantServiceInfo
        services = list(TenantServiceInfo.objects.select_for_update().filter(
            service_id__in=[service.service_id for service in services], tenant_id=tenant.tenant_id).order_by('service_id'))
        components = []
        for service in services:
            if service.create_status != "complete":
                continue
            service_snapshot, _ = groupapp_backup_service.get_service_details(tenant, service)
            service_snapshot["action_type"] = "nothing"
            components.append(service_snapshot)
        if not components:
            return None
        snapshot = app_snapshot_repo.create(
            AppUpgradeSnapshot(
                tenant_id=tenant.tenant_id,
                upgrade_group_id=0,
                snapshot_id=make_uuid(),
                snapshot=json.dumps({
                    "components": components,
                    "component_groups": self._snapshot_source_groups(tenant, app),
                    "component_group": {
                        "group_version": version,
                    },
                }),
            )
        )
        return snapshot

    def get_snapshot_detail(self, app_id: str, version_id: str) -> Optional[dict]:
        relation, _ = self.get_hidden_template(app_id)
        if not relation:
            return None
        version = RainbondCenterAppVersion.objects.filter(
            ID=version_id, app_id=relation.app_model_id, template_type=self.SNAPSHOT_TEMPLATE_TYPE
        ).first()
        if not version:
            return None
        versions = list(
            RainbondCenterAppVersion.objects.filter(
                app_id=relation.app_model_id, template_type=self.SNAPSHOT_TEMPLATE_TYPE
            ).order_by("-create_time", "-ID")
        )
        previous_version = None
        for index, item in enumerate(versions):
            if str(item.ID) != str(version.ID):
                continue
            if index + 1 < len(versions):
                previous_version = versions[index + 1]
            break
        stored_template = json.loads(version.app_template)
        app_template = self._public_template_attributes(stored_template)
        diff_summary = self._empty_diff_summary()
        component_diff_details = self._empty_component_diff_details()
        if previous_version:
            previous_template = self._public_template_attributes(json.loads(previous_version.app_template))
            diff_summary = self._summarize_diff(app_template, previous_template)
            component_diff_details = self._build_component_diff_details(app_template, previous_template)
        detail = {
            "version_id": version.ID,
            "version": version.version,
            "version_alias": version.version_alias,
            "app_version_info": version.app_version_info,
            "create_time": version.create_time.strftime('%Y-%m-%d %H:%M:%S') if version.create_time else None,
            "previous_version": previous_version.version if previous_version else None,
            "has_previous_version": bool(previous_version),
            "diff_summary": diff_summary,
            "component_diff_details": component_diff_details,
            "template": app_template,
            "content_hash": self._content_hash(stored_template),
            "snapshot_id": app_template.get("snapshot_id"),
        }
        detail.update(self._rollback_support_info(app_template))
        return detail

    def delete_snapshot(self, app_id: str, version_id: str) -> bool:
        relation, _ = self.get_hidden_template(app_id)
        if not relation:
            raise ServiceHandleException("snapshot not found", "快照不存在", status_code=404)

        versions = rainbond_app_repo.get_rainbond_app_versions(relation.app_model_id).filter(
            template_type=self.SNAPSHOT_TEMPLATE_TYPE
        )
        target_version = versions.filter(ID=version_id).first()
        if not target_version:
            raise ServiceHandleException("snapshot not found", "快照不存在", status_code=404)

        latest_version = versions.order_by("-create_time").first()
        if latest_version and str(target_version.ID) == str(latest_version.ID):
            raise ServiceHandleException(
                "current snapshot can not delete", "当前版本不允许删除", status_code=400
            )

        target_version.delete()
        return True

    @transaction.atomic
    def rollback_snapshot(self, tenant: Tenants, region: RegionConfig, user: Users, app: ServiceGroup,
                          version_id: str) -> Optional[dict]:
        # NOTE: app.ID is int AutoField; get_hidden_template expects a str id.
        relation, _ = self.get_hidden_template(app.ID)  # type: ignore[arg-type]
        if not relation:
            return None
        target_version = RainbondCenterAppVersion.objects.filter(
            ID=version_id, app_id=relation.app_model_id, template_type=self.SNAPSHOT_TEMPLATE_TYPE
        ).first()
        if not target_version:
            return None
        target_template = json.loads(target_version.app_template)
        if self._template_has_vm_component(target_template):
            raise ServiceHandleException(
                msg="vm snapshot rollback not supported",
                msg_show=self.VM_SNAPSHOT_ROLLBACK_UNSUPPORTED_REASON,
                status_code=400,
            )
        snapshot_id = target_template.get("snapshot_id")
        if not snapshot_id:
            return None

        ServiceGroup.objects.select_for_update().get(
            ID=app.ID, tenant_id=tenant.tenant_id, region_name=region.region_name)

        versions = self._list_snapshot_version_objects(relation.app_model_id)
        current_baseline = self._select_current_baseline_version(app.ID, versions)  # type: ignore[arg-type]
        current_version = current_baseline.version if current_baseline else ""
        current_template = self._build_app_template(
            tenant,
            region,
            user,
            app,
            relation.app_model_id,
            target_version.version,
        )
        rollback_plan = self._build_rollback_component_plan(current_template, target_template)
        logger.info(
            "app version rollback plan app_id=%s target_version=%s changed=%s restored=%s",
            app.ID,
            target_version.version,
            sorted(list(rollback_plan["changed"])),
            sorted(list(rollback_plan["restored"])),
        )

        record = AppUpgradeRecord(
            tenant_id=tenant.tenant_id,
            group_id=app.ID,
            group_key=relation.app_model_id,
            group_name=app.group_name,
            version=target_version.version,
            old_version=current_version,
            status=UpgradeStatus.UPGRADED.value,
            market_name="",
            is_from_cloud=False,
            upgrade_group_id=0,
            snapshot_id=snapshot_id,
            record_type=AppUpgradeRecordType.UPGRADE.value,
            parent_id=0,
        )
        pseudo_component_group = TenantServiceGroup(
            tenant_id=tenant.tenant_id,
            group_name=app.group_name,
            group_alias=app.group_name,
            group_key=relation.app_model_id,
            group_version=target_version.version,
            region_name=region.region_name,
            service_group_id=app.ID,
        )
        app_restore = AppVersionRollbackRestore(
            tenant,
            region,
            user,
            app,
            pseudo_component_group,
            record,
            current_version,
            target_version.version,
            changed_component_identities=rollback_plan["changed"],
            restored_component_identities=rollback_plan["restored"],
            target_template=target_template,
        )
        rollback_record, _ = app_restore.restore()
        return rollback_record.to_dict()  # type: ignore[union-attr]  # NOTE: rollback_record set in _save_new_app


app_version_service = AppVersionService()
