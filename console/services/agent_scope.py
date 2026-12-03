def application_scope(tenant, region_name, app, component=None):
    """Serialize the DB-verified application scope without probing region health."""
    if app.tenant_id != tenant.tenant_id or app.region_name != region_name:
        raise ValueError("application scope mismatch")
    scope = {
        "enterprise_id": tenant.enterprise_id,
        "team_id": tenant.tenant_id,
        "team_name": tenant.tenant_name,
        "region_name": region_name,
        "app_id": str(app.ID),
        "app_name": app.group_name,
    }
    if component is not None:
        if component.tenant_id != tenant.tenant_id or component.service_region != region_name:
            raise ValueError("component scope mismatch")
        scope["component_id"] = component.service_id
    return scope


def find_application_component(tenant_id, region_name, app_id, reference):
    from django.db.models import Q
    from www.models.main import ServiceGroupRelation, TenantServiceInfo

    service_ids = ServiceGroupRelation.objects.filter(
        tenant_id=tenant_id, region_name=region_name, group_id=app_id).values_list("service_id", flat=True)
    return TenantServiceInfo.objects.filter(
        tenant_id=tenant_id, service_region=region_name, service_id__in=service_ids).filter(
            Q(service_id=reference) | Q(service_alias=reference)).first()
