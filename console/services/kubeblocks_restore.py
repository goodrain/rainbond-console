"""Resume a restore without ever resubmitting an accepted/uncertain request."""
import hashlib

from django.db import transaction

from console.models import KubeBlocksRestore
from console.services.app import app_service
from console.repositories.deploy_repo import deploy_repo
from www.models.main import TenantServiceInfo

COMPONENT_TYPES = {
    "mongodb": "mongodb",
    "mdit": "elasticsearch",
    "clickhouse": "clickhouse",
    "mysql": "mysql",
    "postgresql": "postgresql",
    "redis": "redis",
    "rabbitmq": "rabbitmq"
}
TERMINAL = ("complete", "failed", "rejected")


def response(operation, target=None):
    ready = operation.phase == "complete"
    failed = operation.phase in ("failed", "rejected")
    return (409 if failed else 200 if ready else 202), {
        "msg_show": "恢复连接已同步" if ready else "恢复失败，请检查事件" if failed else "恢复处理中，等待集群和连接就绪",
        "bean": {
            "service_id": operation.target_id,
            "service_alias": getattr(target, "service_alias", ""),
            "group_id": operation.progress.get("group_id"),
            "restore_state": operation.phase,
            "restore_id": operation.pk
        }
    }


def restore(service, tenant, user, region, source, backup):
    if not isinstance(backup, str) or not backup.strip():
        return 400, {"msg_show": "备份名称不能为空"}
    component_name = source.k8s_component_name or ""
    engine = next((value for component, value in COMPONENT_TYPES.items() if component_name.endswith("-" + component)), "")
    if not engine:
        return 400, {"msg_show": "不支持的恢复类型"}
    identity = f"{source.tenant_id}:{region}:{source.service_id}:{backup}"
    key = hashlib.sha256(identity.encode()).hexdigest()
    operation, _ = KubeBlocksRestore.objects.get_or_create(key=key,
                                                           defaults={
                                                               "source_id": source.service_id,
                                                               "region": region,
                                                               "backup": backup,
                                                               "engine": engine
                                                           })
    with transaction.atomic():
        operation = KubeBlocksRestore.objects.select_for_update().get(pk=operation.pk)
        if operation.phase == "prepared":
            code, _, target = app_service.create_kubeblocks_component(region=region,
                                                                      tenant=tenant,
                                                                      user=user,
                                                                      service_cname=(source.service_cname + "-restore")[:100],
                                                                      k8s_component_name="",
                                                                      arch=getattr(source, "arch", "amd64") or "amd64")
            if code != 200 or not target:
                return 500, {"msg_show": "创建恢复组件失败"}
            operation.target_id = target.service_id
            group = service.group_service.get_service_group_info(source.service_id)
            operation.progress = {"group_id": group.ID if group else None}
            # Commit the target and submission intent before making the remote call.
            # After a transport failure we cannot prove that no restore was accepted.
            operation.phase = "submitting"
            operation.save()
            submit = True
        else:
            target = TenantServiceInfo.objects.filter(service_id=operation.target_id).first()
            submit = False
    if submit:
        try:
            status, data = service.restore_cluster_from_backup(region, source, target, backup)
        except Exception:
            status, data = 503, {}
        if status == 200:
            name = data.get("bean", {}).get("new_service", "") if isinstance(data, dict) else ""
            with transaction.atomic():
                operation = KubeBlocksRestore.objects.select_for_update().get(pk=operation.pk)
                if isinstance(name, str) and name:
                    operation.cluster_component = name
                if operation.phase not in TERMINAL:
                    operation.phase = "accepted"
                operation.save()
        elif status in (400, 401, 403, 404, 422):
            # Explicit rejection before acceptance: only local component metadata
            # was allocated. Never issue a Cluster delete for an ambiguous result.
            operation.phase = "rejected"
            operation.save()
            service._delete_local_component_metadata(target)
            return response(operation)
    if target is None:
        return 409, {"msg_show": "恢复组件不存在；恢复记录已保留，请检查后处理", "bean": {"restore_state": operation.phase}}
    return reconcile(service, tenant, user, operation, target)


def reconcile(service, tenant, user, operation, target):
    with transaction.atomic():
        operation = KubeBlocksRestore.objects.select_for_update().get(pk=operation.pk)
        if operation.phase in TERMINAL:
            return response(operation, target)
        stage = "waiting_ready"
        try:
            if operation.cluster_component:
                target.k8s_component_name = operation.cluster_component
                target.save(update_fields=["k8s_component_name"])
            if not operation.progress.get("group"):
                service._add_to_application_group(tenant, operation.region, operation.progress["group_id"], target.service_id)
                operation.progress["group"] = True
                operation.save()
            from console.services.kubeblocks_service import region_api
            res, data = region_api.get_kubeblocks_cluster_detail(operation.region, target.service_id)
            if res.get("status") != 200 or not isinstance(data, dict):
                return response(operation, target)
            detail = data.get("bean", {})
            basic = detail.get("basic", {})
            phase = basic.get("status", {}).get("status", "").lower()
            restore_phase = detail.get("restore_phase", "")
            if phase == "failed" or restore_phase in ("Failed", "Cancelled", "Aborted"):
                operation.phase = "failed"
                operation.save()
                return response(operation, target)
            if not operation.cluster_component and basic.get("name"):
                component = next(key for key, value in COMPONENT_TYPES.items() if value == operation.engine)
                operation.cluster_component = basic["name"] + "-" + component
                operation.save()
                target.k8s_component_name = operation.cluster_component
                target.save(update_fields=["k8s_component_name"])
            if phase != "running" or restore_phase in ("Pending", "Creating", "Running"):
                operation.phase = "waiting_ready"
                operation.save()
                return response(operation, target)
            # Read fresh credentials before configuring anything. Never copy the
            # source cluster's endpoint or accounts, including legacy engines.
            stage = "waiting_connection"
            connection = service._fetch_connection_info(operation.region, target.service_id)
            if not operation.progress.get("region"):
                stage = "waiting_region"
                service._create_region_service(tenant, target, user.nick_name)
                operation.progress["region"] = True
                operation.save()
            stage = "waiting_connection"
            target.create_status = "complete"
            target.save(update_fields=["create_status"])
            service._configure_service_ports(tenant,
                                             user,
                                             operation.region,
                                             target,
                                             connect_ctx=connection,
                                             database_type=operation.engine)
            service._add_database_env_vars(tenant,
                                           user,
                                           operation.region,
                                           target,
                                           connect_ctx=connection,
                                           database_type=operation.engine)
            stage = "waiting_deploy"
            if not operation.progress.get("deploy"):
                result = service._deploy_component(tenant, target, user)
                code, _, event_id = service._normalize_deploy_result(result)
                if code != 200:
                    operation.phase = "waiting_deploy"
                    operation.save()
                    return response(operation, target)
                operation.progress["deploy"] = True
                operation.progress["event_id"] = event_id
                operation.save()
            deploy_repo.create_deploy_relation_by_service_id(service_id=target.service_id)
            operation.phase = "complete"
            operation.save()
        except Exception:
            # Reconciliation is retried by POST or the destination detail poll.
            # No credentials/errors are persisted and no accepted cluster is deleted.
            operation.phase = stage
            operation.save()
        return response(operation, target)


def reconcile_target(service, tenant, user, region, target):
    operation = KubeBlocksRestore.objects.filter(target_id=target.service_id, region=region).first()
    if operation:
        return reconcile(service, tenant, user, operation, target)
    return None
