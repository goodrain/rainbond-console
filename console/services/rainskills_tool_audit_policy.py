# -*- coding: utf-8 -*-
from dataclasses import dataclass, replace
from typing import Any, Dict, FrozenSet, Mapping, Optional


@dataclass(frozen=True)
class ToolAuditSpec:
    operation_class: str
    risk: str
    scope: str
    resource_type: str = ""
    action: str = ""
    target_mode: str = "none"


def _write(risk: str, scope: str, resource_type: str = "") -> ToolAuditSpec:
    return ToolAuditSpec("write", risk, scope, resource_type=resource_type)


def _read(scope: str, resource_type: str) -> ToolAuditSpec:
    return ToolAuditSpec("read", "none", scope, resource_type=resource_type)


# This policy is authoritative for the Console audit gate. Keep the explicit
# coverage test in sync whenever the RainSkills-visible tool catalog changes.
MUTABLE_TOOL_POLICY: Dict[str, ToolAuditSpec] = {
    "rainbond_build_component": _write("medium", "component"),
    "rainbond_build_helm_app": _write("medium", "app"),
    "rainbond_change_component_image": _write("medium", "component"),
    "rainbond_check_component": _write("low", "component"),
    "rainbond_check_helm_app": _write("low", "app"),
    "rainbond_check_yaml_app": _write("low", "app"),
    "rainbond_close_apps": _write("medium", "app"),
    "rainbond_complete_app_share": _write("low", "app"),
    "rainbond_copy_app": _write("medium", "app"),
    "rainbond_create_app": _write("medium", "team"),
    "rainbond_create_app_from_snapshot_version": _write("medium", "app"),
    "rainbond_create_app_from_yaml": _write("medium", "app"),
    "rainbond_create_app_share_record": _write("low", "app"),
    "rainbond_create_app_upgrade_record": _write("low", "app"),
    "rainbond_create_app_version_snapshot": _write("low", "app"),
    "rainbond_create_component": _write("medium", "component"),
    "rainbond_create_component_from_image": _write("medium", "component"),
    "rainbond_create_component_from_package": _write("medium", "component"),
    "rainbond_create_component_from_source": _write("medium", "component"),
    "rainbond_create_gateway_rules": _write("medium", "app"),
    "rainbond_create_kubeblocks_cluster": _write("medium", "app", "kubeblocks_cluster"),
    "rainbond_create_region": _write("medium", "enterprise"),
    "rainbond_delete_app": _write("high", "app"),
    "rainbond_delete_app_share_record": _write("high", "app"),
    "rainbond_delete_app_version_rollback_record": _write("high", "app"),
    "rainbond_delete_app_version_snapshot": _write("high", "app"),
    "rainbond_delete_component": _write("high", "component"),
    "rainbond_delete_kubeblocks_cluster": _write("high", "app", "kubeblocks_cluster"),
    "rainbond_delete_package_upload": _write("low", "component"),
    "rainbond_delete_region": _write("high", "enterprise"),
    "rainbond_deploy_app_upgrade_record": _write("medium", "app"),
    "rainbond_execute_app_upgrade_record": _write("medium", "app"),
    "rainbond_exec": _write("high", "component", "component_exec"),
    "rainbond_giveup_app_share": _write("low", "app"),
    "rainbond_horizontal_scale_component": _write("medium", "component"),
    "rainbond_get_component_check_result": _write("low", "component", "component_source"),
    "rainbond_get_yaml_app_check_result": _write("low", "app", "app_components"),
    "rainbond_init_package_upload": _write("low", "component"),
    "rainbond_install_app_by_market": _write("medium", "app"),
    "rainbond_install_app_model": _write("medium", "app"),
    "rainbond_install_platform_plugin": _write("medium", "enterprise", "platform_plugin"),
    "rainbond_manage_component_autoscaler": _write("medium", "component"),
    "rainbond_manage_component_connection_envs": _write("medium", "component"),
    "rainbond_manage_component_dependency": _write("medium", "component"),
    "rainbond_manage_component_envs": _write("medium", "component"),
    "rainbond_manage_component_ports": _write("medium", "component"),
    "rainbond_manage_component_probe": _write("medium", "component"),
    "rainbond_manage_component_storage": _write("medium", "component"),
    "rainbond_manage_gateway_rules": _write("medium", "app", "app_gateway"),
    "rainbond_operate_app": _write("medium", "component", "component_runtime"),
    "rainbond_publish_snapshot_to_store": _write("medium", "app"),
    "rainbond_replace_component_package": _write("medium", "component"),
    "rainbond_rewrite_snapshot_images": _write("medium", "app"),
    "rainbond_rollback_app_upgrade_record": _write("medium", "app"),
    "rainbond_rollback_app_version_snapshot": _write("medium", "app"),
    "rainbond_start_app_share_event": _write("low", "app"),
    "rainbond_submit_app_share_info": _write("low", "app"),
    "rainbond_update_component_build_source": _write("medium", "component"),
    "rainbond_update_region": _write("medium", "enterprise"),
    "rainbond_upgrade_app": _write("medium", "app"),
    "rainbond_vertical_scale_component": _write("medium", "component"),
    "rainbond_create_ai_engine_model_download": _write("medium", "team", "ai_engine_model"),
    "rainbond_delete_ai_engine_team_model": _write("high", "team", "ai_engine_model"),
    "rainbond_create_ai_engine_instance": _write("medium", "team", "ai_engine_instance"),
    "rainbond_update_ai_engine_instance_state": _write("medium", "team", "ai_engine_instance_runtime"),
    "rainbond_delete_ai_engine_instance": _write("high", "team", "ai_engine_instance"),
}

READ_ONLY_TOOL_POLICY: Dict[str, ToolAuditSpec] = {
    "rainbond_list_platform_plugins": _read("enterprise", "platform_plugin"),
    "rainbond_get_ai_engine_capabilities": _read("team", "ai_engine"),
    "rainbond_get_ai_engine_resource_capacity": _read("team", "ai_engine_resource"),
    "rainbond_search_ai_engine_model_catalog": _read("team", "ai_engine_model"),
    "rainbond_get_ai_engine_model_catalog_detail": _read("team", "ai_engine_model"),
    "rainbond_list_ai_engine_model_recommendations": _read("team", "ai_engine_model"),
    "rainbond_list_ai_engine_team_models": _read("team", "ai_engine_model"),
    "rainbond_get_ai_engine_team_model": _read("team", "ai_engine_model"),
    "rainbond_get_ai_engine_model_download": _read("team", "ai_engine_model"),
    "rainbond_get_ai_engine_model_download_logs": _read("team", "ai_engine_model"),
    "rainbond_list_ai_engine_instances": _read("team", "ai_engine_instance"),
    "rainbond_get_ai_engine_instance": _read("team", "ai_engine_instance"),
    "rainbond_get_ai_engine_instance_deployment": _read("team", "ai_engine_instance"),
    "rainbond_list_ai_engine_instance_events": _read("team", "ai_engine_instance"),
    "rainbond_get_ai_engine_instance_logs": _read("team", "ai_engine_instance"),
    "rainbond_get_ai_engine_monitoring_overview": _read("team", "ai_engine_monitoring"),
    "rainbond_list_ai_engine_gpu_devices": _read("team", "ai_engine_gpu"),
    "rainbond_get_ai_engine_gpu_device_timeseries": _read("team", "ai_engine_gpu"),
    "rainbond_list_ai_engine_gpu_instance_bindings": _read("team", "ai_engine_gpu"),
    "rainbond_list_ai_engine_gpu_instance_usage": _read("team", "ai_engine_gpu"),
    "rainbond_list_kubeblocks_engines": _read("team", "kubeblocks_engine"),
    "rainbond_get_kubeblocks_connection": _read("component", "kubeblocks_cluster"),
    "rainbond_get_cnb_build_capabilities": _read("team", "cnb_build"),
    "rainbond_get_app_topology": _read("app", "app_topology"),
    "rainbond_get_app_evidence_bundle": _read("app", "app_evidence"),
    "rainbond_get_app_observability_capabilities": _read("app", "app_observability"),
    "rainbond_validate_app_topology_plan": _read("app", "app_topology"),
}

READ_ONLY_TOOL_NAMES: FrozenSet[str] = frozenset({
    "rainbond_analyze_env_conflicts",
    "rainbond_get_app_detail",
    "rainbond_get_app_health_overview",
    "rainbond_get_app_last_upgrade_record",
    "rainbond_get_app_publish_candidates",
    "rainbond_get_app_rollback_records",
    "rainbond_get_app_share_event",
    "rainbond_get_app_share_info",
    "rainbond_get_app_share_record",
    "rainbond_get_app_upgrade_changes",
    "rainbond_get_app_upgrade_detail",
    "rainbond_get_app_upgrade_info",
    "rainbond_get_app_upgrade_record",
    "rainbond_get_app_version_overview",
    "rainbond_get_app_version_rollback_record_detail",
    "rainbond_get_app_version_snapshot_detail",
    "rainbond_get_component_build_logs",
    "rainbond_get_component_build_source",
    "rainbond_get_component_detail",
    "rainbond_get_component_events",
    "rainbond_get_component_logs",
    "rainbond_get_component_pods",
    "rainbond_get_component_summary",
    "rainbond_get_config_file",
    "rainbond_get_copy_app_info",
    "rainbond_get_current_user",
    "rainbond_get_operation_failure_context",
    "rainbond_get_package_upload_status",
    "rainbond_get_pod_detail",
    "rainbond_get_region_detail",
    "rainbond_get_region_node_detail",
    "rainbond_get_team_apps",
    "rainbond_list_app_share_events",
    "rainbond_list_app_share_records",
    "rainbond_list_app_version_rollback_records",
    "rainbond_list_app_version_snapshots",
    "rainbond_query_app_model_versions",
    "rainbond_query_app_monitor",
    "rainbond_query_app_monitor_range",
    "rainbond_query_app_upgrade_records",
    "rainbond_query_apps",
    "rainbond_query_cloud_app_models",
    "rainbond_query_cloud_markets",
    "rainbond_query_components",
    "rainbond_query_enterprises",
    "rainbond_query_local_app_models",
    "rainbond_query_region_nodes",
    "rainbond_query_region_rbd_components",
    "rainbond_query_regions",
    "rainbond_query_teams",
    "rainbond_wait_for_build_completion",
}) | frozenset(READ_ONLY_TOOL_POLICY)

_MIXED_TOOL_READ_OPERATIONS: Dict[str, FrozenSet[str]] = {
    "rainbond_manage_component_envs": frozenset({"summary", "list", "view"}),
    "rainbond_manage_component_connection_envs": frozenset({"summary", "list", "view"}),
    "rainbond_manage_component_ports": frozenset({"summary", "list", "view"}),
    "rainbond_manage_component_storage": frozenset({
        "summary", "list", "view", "list_unmounted", "list_available_mounts"
    }),
    "rainbond_manage_component_autoscaler": frozenset({
        "summary", "list", "view", "get_rule", "detail", "records", "history", "logs"
    }),
    "rainbond_manage_component_probe": frozenset({"summary", "list", "view", "get", "detail"}),
    "rainbond_manage_component_dependency": frozenset({"summary", "list", "view"}),
    "rainbond_manage_gateway_rules": frozenset({"summary", "list", "list_http", "list_tcp", "list_certificates", "view"}),
}

_MIXED_TOOL_RESOURCES = {
    "rainbond_manage_component_envs": "component_env",
    "rainbond_manage_component_connection_envs": "component_connection_env",
    "rainbond_manage_component_ports": "component_port",
    "rainbond_manage_component_storage": "component_storage",
    "rainbond_manage_component_autoscaler": "component_autoscaler",
    "rainbond_manage_component_probe": "component_probe",
    "rainbond_manage_component_dependency": "component_dependency",
    "rainbond_manage_gateway_rules": "app_gateway",
}


def _operation(arguments: Optional[Mapping[str, Any]]) -> str:
    if not arguments:
        return ""
    value = arguments.get("operation") or arguments.get("action")
    return value.strip().lower() if isinstance(value, str) else ""


def classify_tool(tool_name: str,
                  arguments: Optional[Mapping[str, Any]] = None) -> ToolAuditSpec:
    action = _operation(arguments)
    if tool_name in _MIXED_TOOL_READ_OPERATIONS:
        resource_type = _MIXED_TOOL_RESOURCES[tool_name]
        policy = MUTABLE_TOOL_POLICY[tool_name]
        if action in _MIXED_TOOL_READ_OPERATIONS[tool_name]:
            return replace(_read(policy.scope, resource_type), action=action)
        return replace(
            policy,
            resource_type=resource_type,
            action=action,
        )
    if tool_name in READ_ONLY_TOOL_POLICY:
        return READ_ONLY_TOOL_POLICY[tool_name]
    if tool_name in READ_ONLY_TOOL_NAMES:
        return ToolAuditSpec("read", "none", "enterprise")
    policy = MUTABLE_TOOL_POLICY.get(tool_name, _write("medium", "enterprise"))
    if tool_name == "rainbond_operate_app":
        service_ids = arguments.get("service_ids") if arguments else None
        ids = [item for item in service_ids
               if isinstance(item, str) and item] if isinstance(service_ids, list) else []
        target_mode = "single" if len(ids) == 1 else "multiple" if len(ids) > 1 else "all"
        scope = "component" if target_mode == "single" else "app"
        return replace(policy, scope=scope, action=action, target_mode=target_mode)
    return replace(policy, action=action)
