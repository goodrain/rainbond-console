"""Read delivery versions through the existing application upgrade workflow, without publishing them."""
from __future__ import annotations

import copy
import json

from types import SimpleNamespace
from typing import Any
from uuid import UUID

from console.repositories.delivery_template_repo import DeliveryRepository
from console.services.delivery_manifest import DeliveryError


class DeliveryUpgradeSource:
    def __init__(self, models: Any = None, gateway: Any = None) -> None:
        self.models, self.gateway = models, gateway

    def template(self, enterprise_id: str, key: str) -> Any:
        try:
            identifier = UUID(str(key))
        except (ValueError, TypeError):
            return None
        templates = DeliveryRepository(self.models).models.DeliveryTemplate.objects.filter(enterprise_id=enterprise_id)
        template = templates.filter(id=identifier).first()
        return template or self._legacy_template(enterprise_id, identifier.hex, templates)

    @staticmethod
    def _legacy_versions(enterprise_id: str, key: str) -> Any:
        from django.apps import apps
        return apps.get_model("console", "RainbondCenterAppVersion").objects.filter(enterprise_id=enterprise_id, app_id=key)

    def _legacy_template(self, enterprise_id: str, key: str, templates: Any) -> Any:
        from django.apps import apps
        # The independent delivery executor can run without the legacy Console models.
        try:
            catalog_model = apps.get_model("console", "RainbondCenterApp")
        except LookupError:
            return None
        catalog = catalog_model.objects.filter(enterprise_id=enterprise_id, app_id=key, source="local",
                                               scope="enterprise").first()
        if not catalog:
            return None
        versions = self._legacy_versions(enterprise_id, key).filter(source="local",
                                                                    scope="enterprise",
                                                                    is_complete=True,
                                                                    group_id__gt=0).exclude(template_type="application_version")
        origins = list(versions.order_by().values_list("group_id", "share_team").distinct()[:2])
        if len(origins) != 1:
            return None
        app_id, team_name = origins[0]
        if catalog.create_team and catalog.create_team != team_name:
            return None
        tenant = apps.get_model("www", "Tenants").objects.filter(enterprise_id=enterprise_id, tenant_name=team_name).first()
        if not tenant:
            return None
        app = apps.get_model("www", "ServiceGroup").objects.filter(ID=app_id, tenant_id=tenant.tenant_id).first()
        if not app:
            return None
        template = templates.filter(team_name=team_name, app_id=str(app_id), region_name=app.region_name).first()
        if template:
            template._legacy_catalog_key = key
        return template

    def model(self, enterprise_id: str, key: str) -> Any:
        template = self.template(enterprise_id, key)
        if not template or getattr(template, "_legacy_catalog_key", None):
            return None
        return SimpleNamespace(app_name=template.name,
                               app_id=template.id.hex,
                               create_user=None,
                               create_team=template.team_name,
                               pic=template.logo,
                               source="local",
                               describe=template.description,
                               is_official=False,
                               details=template.details,
                               is_delivery_source=True)

    def _versions(self, template: Any, team_name: str | None) -> Any:
        versions = template.versions.filter(deleted_at__isnull=True)
        if team_name != template.team_name:
            published = DeliveryRepository(self.models).models.DeliveryListingRequest.objects.filter(
                version__template=template, publication_status="published", destination__type="local")
            versions = versions.filter(pk__in=published.values_list("version_id", flat=True))
        return versions.order_by("-created_at")

    def version_options(self, enterprise_id: str, key: str, team_name: str | None) -> list[Any] | None:
        template = self.template(enterprise_id, key)
        if not template:
            return None
        legacy_key = getattr(template, "_legacy_catalog_key", None)
        options: dict[str, SimpleNamespace] = {}
        if legacy_key:
            for row in self._legacy_versions(enterprise_id, legacy_key).order_by("-update_time"):
                options.setdefault(row.version, SimpleNamespace(version=row.version, update_time=row.update_time))
        if team_name:
            for row in self._versions(template, team_name):
                options.setdefault(row.version, SimpleNamespace(version=row.version, update_time=row.created_at))
        return list(options.values())

    def manifest(self, enterprise_id: str, key: str, version: str, team_name: str | None) -> dict | None:
        template = self.template(enterprise_id, key)
        if not template:
            return None
        legacy_key = getattr(template, "_legacy_catalog_key", None)
        if legacy_key and self._legacy_versions(enterprise_id, legacy_key).filter(version=version).exists():
            # Preserve the original manifest and rollback semantics for existing versions.
            return None
        row = self._versions(template, team_name).filter(version=version).first() if team_name else None
        if not row:
            raise DeliveryError("此模板版本已删除或不可用于目标团队升级", 403)
        published = None
        if team_name != template.team_name:
            listing = row.listings.filter(publication_status="published",
                                          destination__type="local").select_related("publication_task").first()
            published = listing.publication_task.result.get(
                "published_manifest") if listing and listing.publication_task else None
            if not published:
                raise DeliveryError("模板同步尚未完成，暂不能升级", 409)
        gateway = self.gateway
        if gateway is None:
            from console.services.delivery_gateway import DeliveryGateway
            gateway = DeliveryGateway()
        manifest = gateway.upgrade_manifest(row, published)
        if legacy_key:
            manifest = self._legacy_manifest(enterprise_id, legacy_key, manifest)
        return manifest

    def _legacy_manifest(self, enterprise_id: str, key: str, manifest: dict) -> dict:
        # Keep component identities used by the installed application and all references to them.
        previous = self._legacy_versions(enterprise_id, key).filter(is_complete=True).order_by("-create_time").first()
        try:
            original = json.loads(previous.app_template)
        except (AttributeError, TypeError, ValueError):
            raise DeliveryError("原应用模板已损坏，无法关联交付版本", 409)
        components = {component["service_id"]: component for component in original.get("apps", [])}
        identities = {}
        for component in manifest.get("apps", []):
            old = components.get(component["service_id"])
            if old:
                for field in ("service_key", "service_share_uuid"):
                    if component.get(field) and old.get(field):
                        identities[component[field]] = old[field]

        def remap(value: Any) -> Any:
            if isinstance(value, list):
                return [remap(item) for item in value]
            if isinstance(value, dict):
                return {
                    field: remap(item) if field in reference_fields or isinstance(item, (dict, list)) else item
                    for field, item in value.items()
                }
            return identities.get(value, value) if isinstance(value, str) else value

        reference_fields = {"service_key", "service_share_uuid", "dep_service_key", "component_key", "component_keys"}
        result = remap(copy.deepcopy(manifest))
        result["group_key"] = key
        return result


def target_team_name(enterprise_id: str, tenant_id: str) -> str | None:
    from www.models.main import Tenants
    tenant = Tenants.objects.filter(tenant_id=tenant_id, enterprise_id=enterprise_id).first()
    return tenant.tenant_name if tenant else None


delivery_upgrade_source = DeliveryUpgradeSource()
