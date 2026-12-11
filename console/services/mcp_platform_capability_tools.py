# -*- coding: utf-8 -*-
"""Modular MCP tools exposing high-leverage Rainbond platform capabilities:
- KubeBlocks managed databases (list engines, create cluster, get connection, delete cluster)
- CNB authoritative build capabilities
- Multi-component application topology dry-run validation
"""
import re
from typing import Any, Dict, List, Optional

from console.exception.main import ServiceHandleException

DNS_LABEL_RE = re.compile(r"^[a-z]([-a-z0-9]{0,61}[a-z0-9])?$")
CANONICAL_PORT_PROTOCOLS = ("http", "https", "tcp", "udp", "tcp+udp", "grpc")
MANAGED_DB_IMAGE_HINTS = ("postgres", "mysql", "mariadb", "redis", "mongo", "mongodb")
SECRET_KEY_RE = re.compile(r"(password|passwd|secret|token|key)", re.I)


class MCPPlatformCapabilityTools(object):
    TOOL_NAMES = frozenset({
        "rainbond_list_kubeblocks_engines",
        "rainbond_create_kubeblocks_cluster",
        "rainbond_get_kubeblocks_connection",
        "rainbond_delete_kubeblocks_cluster",
        "rainbond_get_cnb_build_capabilities",
        "rainbond_validate_app_topology_plan",
    })

    def handles(self, name: str) -> bool:
        return name in self.TOOL_NAMES

    def list_tools(self, user: Any = None) -> List[dict]:  # pylint: disable=unused-argument
        return [
            self._tool_list_kubeblocks_engines(),
            self._tool_create_kubeblocks_cluster(),
            self._tool_get_kubeblocks_connection(),
            self._tool_delete_kubeblocks_cluster(),
            self._tool_get_cnb_build_capabilities(),
            self._tool_validate_app_topology_plan(),
        ]

    def call_tool(self, user: Any, name: str, arguments: Optional[dict] = None, host_service: Any = None) -> dict:
        args = arguments or {}
        if name == "rainbond_list_kubeblocks_engines":
            return self.list_kubeblocks_engines(user, args, host_service)
        if name == "rainbond_create_kubeblocks_cluster":
            return self.create_kubeblocks_cluster(user, args, host_service)
        if name == "rainbond_get_kubeblocks_connection":
            return self.get_kubeblocks_connection(user, args, host_service)
        if name == "rainbond_delete_kubeblocks_cluster":
            return self.delete_kubeblocks_cluster(user, args, host_service)
        if name == "rainbond_get_cnb_build_capabilities":
            return self.get_cnb_build_capabilities(args)
        if name == "rainbond_validate_app_topology_plan":
            return self.validate_app_topology_plan(args)
        raise ServiceHandleException(msg="unknown capability tool", msg_show="不支持的平台能力工具", status_code=400)

    @staticmethod
    def _require_str(args: dict, key: str) -> str:
        val = args.get(key)
        if not isinstance(val, str) or not val.strip():
            raise ServiceHandleException(msg=f"{key} required", msg_show=f"参数 {key} 不能为空", status_code=400)
        return val.strip()

    @staticmethod
    def _require_int(args: dict, key: str) -> int:
        val = args.get(key)
        if isinstance(val, bool) or val is None:
            raise ServiceHandleException(msg=f"{key} required", msg_show=f"参数 {key} 必须是整数", status_code=400)
        try:
            return int(val)
        except (TypeError, ValueError):
            raise ServiceHandleException(msg=f"invalid {key}", msg_show=f"参数 {key} 必须是整数", status_code=400)

    def list_kubeblocks_engines(self, user: Any, args: dict, host_service: Any = None) -> dict:
        from console.services.kubeblocks_service import kubeblocks_service

        region_name = self._require_str(args, "region_name")
        team_name = args.get("team_name")
        if host_service is not None and isinstance(team_name, str) and team_name.strip():
            host_service._get_team_region_context(user, team_name.strip(), region_name)
        engines = kubeblocks_service.get_supported_databases(region_name) or []
        storage_classes = kubeblocks_service.get_storage_classes(region_name) or []
        return {
            "region_name": region_name,
            "available": bool(engines),
            "engines": engines,
            "storage_classes": storage_classes,
        }

    def create_kubeblocks_cluster(self, user: Any, args: dict, host_service: Any = None) -> dict:
        from console.services.app import app_service
        from console.services.kubeblocks_service import kubeblocks_service

        if host_service is None:
            raise ServiceHandleException(msg="missing host context", msg_show="缺少控制台上下文", status_code=500)
        team_name = self._require_str(args, "team_name")
        region_name = self._require_str(args, "region_name")
        app_id = self._require_int(args, "app_id")
        team, app = host_service._get_team_app_context(user, team_name, region_name, app_id)

        cluster_name = self._require_str(args, "cluster_name")
        database_type = self._require_str(args, "database_type")
        version = self._require_str(args, "version")
        cpu = args.get("cpu", "500m")
        memory = args.get("memory", "512Mi")
        storage_size = args.get("storage_size", "10Gi")
        replicas = int(args.get("replicas", 1))
        k8s_component_name = str(args.get("k8s_component_name") or "").strip()
        if k8s_component_name and app_service.is_k8s_component_name_duplicate(app.ID, k8s_component_name):
            raise ServiceHandleException(
                msg="k8s component name exists",
                msg_show="Kubernetes 组件名称已存在",
                status_code=400,
            )

        creation_params = {
            "cluster_name": cluster_name,
            "service_cname": cluster_name,
            "k8s_component_name": k8s_component_name,
            "k8s_app": k8s_component_name,
            "group_id": app.ID,
            "database_type": database_type,
            "version": version,
            "cpu": str(cpu),
            "memory": str(memory),
            "storage_size": str(storage_size),
            "replicas": replicas,
        }
        if args.get("storage_class"):
            creation_params["storage_class"] = str(args["storage_class"]).strip()

        success, result_data, error_msg = kubeblocks_service.create_complete_kubeblocks_component(
            tenant=team,
            user=user,
            region_name=region_name,
            creation_params=creation_params,
        )
        if not success:
            raise ServiceHandleException(
                msg=error_msg or "create kubeblocks cluster failed",
                msg_show=error_msg or "创建 KubeBlocks 数据库集群失败",
                status_code=500,
            )
        return {
            "app_id": app.ID,
            "team_name": team_name,
            "region_name": region_name,
            "cluster_name": cluster_name,
            "database_type": database_type,
            "version": version,
            "service_id": result_data.get("service_id") if isinstance(result_data, dict) else None,
            "service_alias": result_data.get("service_alias") if isinstance(result_data, dict) else None,
            "result": result_data,
        }

    def get_kubeblocks_connection(self, user: Any, args: dict, host_service: Any = None) -> dict:
        from console.services.kubeblocks_service import kubeblocks_service

        if host_service is None:
            raise ServiceHandleException(msg="missing host context", msg_show="缺少控制台上下文", status_code=500)
        team_name = self._require_str(args, "team_name")
        region_name = self._require_str(args, "region_name")
        app_id = self._require_int(args, "app_id")
        service_id = self._require_str(args, "service_id")
        _, _, service = host_service._get_team_app_service_context(user, team_name, region_name, app_id, service_id)

        detail = kubeblocks_service.get_cluster_detail(region_name, service.service_id) or {}
        status = kubeblocks_service.get_kubeblocks_service_status(region_name, service.service_id, cluster_detail=detail) or {}
        raw_conn = detail.get("connection_info") or detail.get("basic") or {}
        safe_conn: Dict[str, Any] = {}
        redacted_keys: List[str] = []
        if isinstance(raw_conn, dict):
            for k, v in raw_conn.items():
                if SECRET_KEY_RE.search(str(k)):
                    redacted_keys.append(str(k))
                    safe_conn[k] = "[REDACTED]"
                else:
                    safe_conn[k] = v
        return {
            "service_id": service.service_id,
            "service_cname": getattr(service, "service_cname", ""),
            "status": status,
            "connection": safe_conn,
            "redacted_secret_keys": redacted_keys,
            "note": "敏感凭据字段默认脱敏；在组件依赖接线时优先使用平台连接环境变量或受控密钥引用。",
        }

    def delete_kubeblocks_cluster(self, user: Any, args: dict, host_service: Any = None) -> dict:
        from console.services.kubeblocks_service import kubeblocks_service

        if host_service is None:
            raise ServiceHandleException(msg="missing host context", msg_show="缺少控制台上下文", status_code=500)
        team_name = self._require_str(args, "team_name")
        region_name = self._require_str(args, "region_name")
        app_id = self._require_int(args, "app_id")
        service_id = self._require_str(args, "service_id")
        _, _, service = host_service._get_team_app_service_context(user, team_name, region_name, app_id, service_id)
        kubeblocks_service.delete_kubeblocks_cluster([service.service_id], region_name)
        return {
            "deleted": True,
            "service_id": service.service_id,
            "region_name": region_name,
        }

    def get_cnb_build_capabilities(self, args: dict) -> dict:
        from console.utils import cnb_build

        requested = args.get("languages")
        languages = requested if isinstance(requested, list) and requested else [
            "Node.js", "Python", "Golang", "Java-maven", "PHP", ".NetCore", "static"
        ]
        items = []
        for raw_lang in languages:
            lang = str(raw_lang or "").strip()
            if not lang:
                continue
            normalized = cnb_build.normalize_language(lang)
            supported = bool(cnb_build.supports_cnb_build_strategy(normalized))
            policy = cnb_build.get_cnb_policy_definition(normalized) if supported else None
            items.append({
                "requested": lang,
                "normalized_language": normalized,
                "supports_cnb": supported,
                "requires_dockerfile": False if supported else True,
                "policy": policy,
            })
        return {
            "default_strategy": "cnb",
            "capabilities": items,
            "note": "Rainbond 原生支持 CNB 源码构建；受支持语言无需为部署强行手写 Dockerfile。",
        }

    def validate_app_topology_plan(self, args: dict) -> dict:
        """Pure read-only dry-run validation of a multi-component app plan.
        Returns all detected errors and warnings in a single pass.
        """
        components = args.get("components")
        if not isinstance(components, list) or not components:
            raise ServiceHandleException(
                msg="components must be a non-empty list",
                msg_show="参数 components 必须是非空数组",
                status_code=400,
            )

        errors: List[Dict[str, Any]] = []
        warnings: List[Dict[str, Any]] = []
        seen_names = set()
        seen_k8s_names = set()
        by_name: Dict[str, dict] = {}

        for idx, comp in enumerate(components):
            if not isinstance(comp, dict):
                errors.append({"index": idx, "code": "E_INVALID_COMPONENT", "message": "组件项必须是对象"})
                continue
            name = str(comp.get("name") or "").strip()
            if not name:
                errors.append({"index": idx, "code": "E_MISSING_NAME", "message": "缺少组件名称 name"})
                continue
            if name in seen_names:
                errors.append({"component": name, "code": "E_DUPLICATE_NAME", "message": f"组件名 {name} 重复"})
            seen_names.add(name)
            by_name[name] = comp

            k8s_name = str(comp.get("k8s_component_name") or "").strip()
            if k8s_name:
                if not DNS_LABEL_RE.match(k8s_name):
                    errors.append({
                        "component": name,
                        "code": "E_INVALID_K8S_NAME",
                        "message": f"k8s_component_name '{k8s_name}' 必须是合法小写 DNS 标签",
                    })
                elif k8s_name in seen_k8s_names:
                    errors.append({
                        "component": name,
                        "code": "E_DUPLICATE_K8S_NAME",
                        "message": f"k8s_component_name '{k8s_name}' 重复",
                    })
                seen_k8s_names.add(k8s_name)

            source_kind = str(comp.get("source_kind") or "").strip().lower()
            if source_kind not in ("source", "image", "package", "kubeblocks", "template"):
                errors.append({
                    "component": name,
                    "code": "E_INVALID_SOURCE_KIND",
                    "message": f"不支持的 source_kind '{source_kind}'，可选: source/image/package/kubeblocks/template",
                })

            image = str(comp.get("image") or "").lower()
            if source_kind == "image" and any(hint in image for hint in MANAGED_DB_IMAGE_HINTS):
                warnings.append({
                    "component": name,
                    "code": "W_PREFER_KUBEBLOCKS",
                    "message": f"检测到数据库/缓存镜像 '{comp.get('image')}'；若目标集群支持 KubeBlocks，建议优先使用 rainbond_create_kubeblocks_cluster 创建托管数据库。",
                })
                if not comp.get("volumes") and not comp.get("storage"):
                    warnings.append({
                        "component": name,
                        "code": "W_MISSING_DB_STORAGE",
                        "message": f"有状态镜像组件 '{name}' 未声明持久化存储卷，重启后数据可能丢失。",
                    })

            ports = comp.get("ports") or []
            if not isinstance(ports, list):
                errors.append({"component": name, "code": "E_INVALID_PORTS", "message": "ports 必须是数组"})
            else:
                seen_ports = set()
                for p in ports:
                    if not isinstance(p, dict):
                        errors.append({"component": name, "code": "E_INVALID_PORT_ITEM", "message": "端口项必须是对象"})
                        continue
                    port_num = p.get("port")
                    if not isinstance(port_num, int) or port_num < 1 or port_num > 65535:
                        errors.append({"component": name, "code": "E_INVALID_PORT_NUMBER", "message": f"无效端口号: {port_num}"})
                    elif port_num in seen_ports:
                        errors.append({"component": name, "code": "E_DUPLICATE_PORT", "message": f"端口 {port_num} 重复"})
                    else:
                        seen_ports.add(port_num)
                    proto = str(p.get("protocol") or "").strip().lower()
                    if proto == "stream":
                        warnings.append({
                            "component": name,
                            "code": "W_LEGACY_STREAM_PROTOCOL",
                            "message": f"端口 {port_num} 使用了历史协议名 stream，请改用规范协议 tcp（服务端也会自动归一化为 tcp）。",
                        })
                    elif proto not in CANONICAL_PORT_PROTOCOLS:
                        errors.append({
                            "component": name,
                            "code": "E_INVALID_PORT_PROTOCOL",
                            "message": f"端口 {port_num} 协议 '{proto}' 无效，允许值: {', '.join(CANONICAL_PORT_PROTOCOLS)}",
                        })

        # Dependency reference & cycle checks + topological order (provider -> consumer)
        deps_map: Dict[str, List[str]] = {}
        for name, comp in by_name.items():
            raw_deps = comp.get("depends_on") or []
            if not isinstance(raw_deps, list):
                errors.append({"component": name, "code": "E_INVALID_DEPENDS_ON", "message": "depends_on 必须是数组"})
                deps_map[name] = []
                continue
            valid_deps = []
            for dep in raw_deps:
                dep_name = str(dep or "").strip()
                if dep_name == name:
                    errors.append({"component": name, "code": "E_SELF_DEPENDENCY", "message": "组件不能依赖自身"})
                elif dep_name not in by_name:
                    errors.append({
                        "component": name,
                        "code": "E_MISSING_DEPENDENCY",
                        "message": f"依赖组件 '{dep_name}' 不在当前规划列表中",
                    })
                else:
                    valid_deps.append(dep_name)
            deps_map[name] = valid_deps

        order: List[str] = []
        visiting = set()
        visited = set()

        def dfs(node: str) -> None:
            if node in visited:
                return
            if node in visiting:
                errors.append({"component": node, "code": "E_DEPENDENCY_CYCLE", "message": f"检测到循环依赖: {node}"})
                return
            visiting.add(node)
            for dep in deps_map.get(node, []):
                dfs(dep)
            visiting.remove(node)
            visited.add(node)
            order.append(node)

        for name in by_name:
            dfs(name)

        return {
            "valid": len(errors) == 0,
            "component_count": len(by_name),
            "recommended_execution_order": order if len(errors) == 0 else [],
            "errors": errors,
            "warnings": warnings,
        }

    @staticmethod
    def _tool_list_kubeblocks_engines() -> dict:
        return {
            "name": "rainbond_list_kubeblocks_engines",
            "description": "查询目标集群支持的 KubeBlocks 托管数据库引擎、可用版本及存储类（只读）。部署 PostgreSQL/MySQL/Redis/MongoDB 前优先调用。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "region_name": {"type": "string", "description": "集群名称"},
                    "team_name": {"type": "string", "description": "团队名称（可选，用于权限范围校验）"},
                },
                "required": ["region_name"],
            },
        }

    @staticmethod
    def _tool_create_kubeblocks_cluster() -> dict:
        return {
            "name": "rainbond_create_kubeblocks_cluster",
            "description": "在指定应用中创建并部署 KubeBlocks 托管数据库集群（如 PostgreSQL/MySQL/Redis/MongoDB），一次完成创建与部署。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "team_name": {"type": "string", "description": "团队名称"},
                    "region_name": {"type": "string", "description": "集群名称"},
                    "app_id": {"type": "integer", "description": "目标应用 ID"},
                    "cluster_name": {"type": "string", "description": "数据库组件展示名称"},
                    "k8s_component_name": {"type": "string", "description": "Kubernetes 组件英文名（小写 DNS 标签，可选）"},
                    "database_type": {"type": "string", "description": "数据库引擎类型（来自 rainbond_list_kubeblocks_engines）"},
                    "version": {"type": "string", "description": "引擎版本（来自 rainbond_list_kubeblocks_engines）"},
                    "cpu": {"type": "string", "description": "CPU 配额，如 500m / 1000m", "default": "500m"},
                    "memory": {"type": "string", "description": "内存配额，如 512Mi / 1Gi", "default": "512Mi"},
                    "storage_size": {"type": "string", "description": "存储容量，如 10Gi", "default": "10Gi"},
                    "storage_class": {"type": "string", "description": "存储类名称（可选）"},
                    "replicas": {"type": "integer", "minimum": 1, "description": "副本数，默认 1", "default": 1},
                },
                "required": ["team_name", "region_name", "app_id", "cluster_name", "database_type", "version"],
            },
        }

    @staticmethod
    def _tool_get_kubeblocks_connection() -> dict:
        return {
            "name": "rainbond_get_kubeblocks_connection",
            "description": "获取已创建的 KubeBlocks 数据库集群运行状态与脱敏连接信息（只读）。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "team_name": {"type": "string", "description": "团队名称"},
                    "region_name": {"type": "string", "description": "集群名称"},
                    "app_id": {"type": "integer", "description": "应用 ID"},
                    "service_id": {"type": "string", "description": "KubeBlocks 组件 service_id"},
                },
                "required": ["team_name", "region_name", "app_id", "service_id"],
            },
        }

    @staticmethod
    def _tool_delete_kubeblocks_cluster() -> dict:
        return {
            "name": "rainbond_delete_kubeblocks_cluster",
            "description": "删除指定 KubeBlocks 托管数据库集群（高风险破坏性操作，必须获得用户明确确认）。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "team_name": {"type": "string", "description": "团队名称"},
                    "region_name": {"type": "string", "description": "集群名称"},
                    "app_id": {"type": "integer", "description": "应用 ID"},
                    "service_id": {"type": "string", "description": "KubeBlocks 组件 service_id"},
                },
                "required": ["team_name", "region_name", "app_id", "service_id"],
            },
        }

    @staticmethod
    def _tool_get_cnb_build_capabilities() -> dict:
        return {
            "name": "rainbond_get_cnb_build_capabilities",
            "description": "查询 Rainbond 权威 CNB 源码构建能力与支持语言策略（只读），用于判断项目是否可直接走平台源码构建而无需手写 Dockerfile。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "languages": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "需要查询的语言列表（可选，留空返回全部主流语言）",
                    }
                },
            },
        }

    @staticmethod
    def _tool_validate_app_topology_plan() -> dict:
        return {
            "name": "rainbond_validate_app_topology_plan",
            "description": "对拟部署的多组件应用拓扑计划做只读 dry-run 校验，一次性返回所有命名、端口协议、依赖环路、缺失提供方和持久化建议，并输出 provider→consumer 推荐执行顺序。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "components": {
                        "type": "array",
                        "description": "拟部署的组件规划列表",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "k8s_component_name": {"type": "string"},
                                "source_kind": {"type": "string", "enum": ["source", "image", "package", "kubeblocks", "template"]},
                                "image": {"type": "string"},
                                "ports": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "port": {"type": "integer"},
                                            "protocol": {"type": "string"},
                                        },
                                        "required": ["port", "protocol"],
                                    },
                                },
                                "depends_on": {"type": "array", "items": {"type": "string"}},
                                "volumes": {"type": "array", "items": {"type": "object"}},
                            },
                            "required": ["name", "source_kind"],
                        },
                    }
                },
                "required": ["components"],
            },
        }


mcp_platform_capability_tools = MCPPlatformCapabilityTools()
