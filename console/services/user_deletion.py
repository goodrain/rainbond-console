# -*- coding: utf-8 -*-
"""Enterprise user offboarding with an atomic team ownership handover."""
import hashlib
import json
import logging
import re
from typing import Any, Dict, List, Optional

from django.db import transaction
from django.db.models import Count, Q

from console.exception.main import ServiceHandleException
from console.models.main import EnterpriseUserPerm
from console.services.operation_log import Operation, OperationModule, operation_log_service
from console.services.user_services import user_services
from www.models.main import PermRelTenant, ServiceGroup, TenantEnterprise, Tenants, Users

logger = logging.getLogger("default")


class UserDeletionService:
    @staticmethod
    def _user_id(value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, (int, str)) or not re.fullmatch(r"[1-9][0-9]*", str(value)):
            raise ServiceHandleException("invalid user id", "接收人用户标识不正确")
        result = int(value)
        if result > 2147483647:
            raise ServiceHandleException("invalid user id", "接收人用户标识不正确")
        return result

    def _context(self, enterprise_id: str, user_id: Any, actor: Users) -> Users:
        actor_id = getattr(actor, "user_id", None)
        if isinstance(actor_id, bool) or not isinstance(actor_id, int):
            raise ServiceHandleException("administrator required", "仅平台管理员可以删除用户和移交其团队", status_code=403)
        current_actor = Users.objects.filter(user_id=actor_id, enterprise_id=enterprise_id, is_active=True).first()
        permission = EnterpriseUserPerm.objects.filter(user_id=actor_id, enterprise_id=enterprise_id).first()
        if not current_actor or not (current_actor.sys_admin or permission and "admin" in permission.identity.split(",")):
            raise ServiceHandleException("administrator required", "仅平台管理员可以删除用户和移交其团队", status_code=403)
        target = Users.objects.filter(user_id=self._user_id(user_id), enterprise_id=enterprise_id).first()
        if not target:
            raise ServiceHandleException("user not found", "未找到该用户", status_code=404)
        if target.pk == current_actor.pk:
            raise ServiceHandleException("cannot delete yourself", "不能删除当前登录用户", status_code=403)
        target_permissions = EnterpriseUserPerm.objects.filter(user_id=target.pk)
        if target.sys_admin or target_permissions.filter(is_initial_enterprise_admin=True).exists():
            raise ServiceHandleException("protected administrator", "不能删除系统管理员或初始企业管理员", status_code=403)
        target_is_admin = any("admin" in item.identity.split(",") for item in target_permissions)
        if target_is_admin:
            other_permissions = EnterpriseUserPerm.objects.filter(enterprise_id=enterprise_id).exclude(user_id=target.pk)
            if not any("admin" in item.identity.split(",") for item in other_permissions):
                raise ServiceHandleException("last administrator", "不能删除最后一个企业管理员", status_code=403)
        return target

    @staticmethod
    def _owned_teams(enterprise_id: str, target: Users, lock: bool = False) -> List[Tenants]:
        queryset = Tenants.objects.filter(creater=target.pk).order_by("ID")
        if lock:
            queryset = queryset.select_for_update()
        teams = list(queryset)
        if any(team.enterprise_id != enterprise_id for team in teams):
            raise ServiceHandleException("ownership outside enterprise", "该用户拥有其他企业的团队，请先处理其团队归属", status_code=409)
        return teams

    @staticmethod
    def _version(enterprise_id: str, target: Users, teams: List[Tenants]) -> str:
        value = [enterprise_id, target.pk, sorted(team.tenant_id for team in teams)]
        return hashlib.sha256(json.dumps(value, separators=(",", ":")).encode("utf-8")).hexdigest()

    def preview(self, enterprise_id: str, user_id: Any, actor: Users) -> dict:
        target = self._context(enterprise_id, user_id, actor)
        owned = self._owned_teams(enterprise_id, target)
        joined_ids = PermRelTenant.objects.filter(user_id=target.pk).values_list("tenant_id", flat=True)
        joined = list(
            Tenants.objects.filter(enterprise_id=enterprise_id, ID__in=joined_ids).exclude(creater=target.pk).order_by("ID"))
        team_ids = [team.tenant_id for team in owned + joined]
        app_counts = dict(
            ServiceGroup.objects.filter(tenant_id__in=team_ids).values_list("tenant_id").annotate(total=Count("ID")))
        owner_names = {user.pk: user.get_name() for user in Users.objects.filter(user_id__in=[team.creater for team in joined])}

        def serialize(team: Tenants) -> dict:
            return {
                "tenant_id": team.tenant_id,
                "tenant_name": team.tenant_name,
                "tenant_alias": team.tenant_alias or team.tenant_name,
                "app_count": app_counts.get(team.tenant_id, 0),
                "owner_id": team.creater,
                "owner_name": owner_names.get(team.creater, ""),
            }

        return {
            "user_id": target.pk,
            "user_name": target.get_name(),
            "owned_teams": [serialize(team) for team in owned],
            "joined_teams": [serialize(team) for team in joined],
            "ownership_version": self._version(enterprise_id, target, owned),
        }

    def candidates(self,
                   enterprise_id: str,
                   user_id: Any,
                   actor: Users,
                   query: str = "",
                   page: Any = 1,
                   page_size: Any = 20) -> dict:
        target = self._context(enterprise_id, user_id, actor)
        try:
            page, page_size = int(page), int(page_size)
        except (TypeError, ValueError):
            raise ServiceHandleException("invalid pagination", "分页参数不正确")
        if page < 1 or not 1 <= page_size <= 100:
            raise ServiceHandleException("invalid pagination", "页码应大于零，每页数量应在 1 到 100 之间")
        if not isinstance(query, str) or len(query) > 128:
            raise ServiceHandleException("invalid query", "用户搜索条件不正确")
        users = Users.objects.filter(enterprise_id=enterprise_id, is_active=True).exclude(pk=target.pk).order_by("user_id")
        if query.strip():
            users = users.filter(Q(nick_name__icontains=query.strip()) | Q(real_name__icontains=query.strip()))
        total = users.count()
        users = list(users[(page - 1) * page_size:page * page_size])
        owned = self._owned_teams(enterprise_id, target)
        team_ids = {team.pk: team.tenant_id for team in owned}
        memberships: Dict[int, List[str]] = {}
        for member in PermRelTenant.objects.filter(tenant_id__in=team_ids,
                                                   user_id__in=[user.pk for user in users]).order_by("ID"):
            memberships.setdefault(member.user_id, []).append(team_ids[member.tenant_id])
        return {
            "list": [{
                "user_id": user.pk,
                "nick_name": user.nick_name,
                "real_name": user.real_name,
                "member_team_ids": memberships.get(user.pk, []),
            } for user in users],
            "total":
            total,
            "page":
            page,
            "page_size":
            page_size,
        }

    @transaction.atomic
    def delete(self, enterprise_id: str, user_id: Any, actor: Users, data: Optional[dict] = None) -> dict:
        if data is None:
            data = {}
        if not isinstance(data, dict):
            raise ServiceHandleException("invalid deletion plan", "用户交接参数不正确")
        overrides = data.get("owner_overrides", {})
        if not isinstance(overrides, dict):
            raise ServiceHandleException("invalid ownership overrides", "团队接收人分配不正确")
        default = data.get("default_owner_id")
        default = self._user_id(default) if default is not None and default != "" else None
        overrides = {key: self._user_id(value) for key, value in overrides.items()}
        # Stable lock order also serializes a recipient being deleted concurrently.
        user_ids = {self._user_id(user_id), actor.user_id, *overrides.values()}
        if default:
            user_ids.add(default)
        locked_users = list(Users.objects.select_for_update().filter(user_id__in=user_ids).order_by("user_id"))
        list(EnterpriseUserPerm.objects.select_for_update().filter(enterprise_id=enterprise_id).order_by("ID"))
        target = self._context(enterprise_id, user_id, actor)
        teams = self._owned_teams(enterprise_id, target, lock=True)
        version = data.get("ownership_version")
        if (teams or version is not None) and version != self._version(enterprise_id, target, teams):
            raise ServiceHandleException("ownership preview changed",
                                         "团队归属已变化，请刷新交接信息后重试",
                                         status_code=409,
                                         bean={"refresh_preview": True})
        if set(overrides) - {team.tenant_id for team in teams}:
            raise ServiceHandleException("invalid team assignment", "只能为该用户当前拥有的团队指定接收人")
        assignments: Dict[str, int] = {}
        for team in teams:
            receiver_id = overrides.get(team.tenant_id, default)
            if receiver_id is None:
                raise ServiceHandleException("missing team receivers", "请为全部拥有的团队指定接收人")
            assignments[team.tenant_id] = receiver_id
        receivers = {
            user.pk: user
            for user in locked_users if user.enterprise_id == enterprise_id and user.is_active and user.pk != target.pk
        }
        invalid_receivers = set(assignments.values()) - set(receivers)
        if invalid_receivers:
            raise ServiceHandleException("invalid team receiver",
                                         "接收人不存在、已停用、属于其他企业或为待删除用户",
                                         status_code=409,
                                         bean={
                                             "refresh_preview": True,
                                             "invalid_receiver_ids": sorted(invalid_receivers)
                                         })
        enterprise = TenantEnterprise.objects.get(enterprise_id=enterprise_id)
        joined_count = PermRelTenant.objects.filter(user_id=target.pk).exclude(
            tenant_id__in=[team.pk for team in teams]).values("tenant_id").distinct().count()
        oauth, oauth_user = user_services.check_user_is_enterprise_center_user(str(target.pk))
        added_count = 0
        for team in teams:
            receiver = receivers[assignments[team.tenant_id]]
            if not PermRelTenant.objects.filter(tenant_id=team.pk, user_id=receiver.pk).exists():
                PermRelTenant.objects.create(tenant_id=team.pk, user_id=receiver.pk, identity="", enterprise_id=enterprise.pk)
                added_count += 1
            # Membership must exist before the ownership is changed. Existing roles are retained.
            team.creater = receiver.pk
            team.save(update_fields=["creater"])
            comment = operation_log_service.generate_team_comment(operation=Operation.TRUN_OVER,
                                                                  module_name=team.tenant_alias or team.tenant_name,
                                                                  suffix=" 给用户 {}（删除用户 {} 时批量移交）".format(
                                                                      receiver.get_name(), target.get_name()))
            operation_log_service.create_team_log(user=actor,
                                                  comment=comment,
                                                  enterprise_id=enterprise_id,
                                                  team_name=team.tenant_name)
        user_services.delete_user(str(target.pk))
        comment = operation_log_service.generate_generic_comment(operation=Operation.DELETE,
                                                                 module=OperationModule.USER,
                                                                 module_name=target.get_name())
        operation_log_service.create_enterprise_log(user=actor, comment=comment, enterprise_id=enterprise_id)
        if oauth:
            try:
                oauth.delete_user(enterprise_id, oauth_user.oauth_user_id)
            except Exception:
                logger.exception("Enterprise identity provider user deletion failed")
                raise ServiceHandleException("identity provider unavailable", "外部认证服务删除失败，本地用户与团队交接已回滚", status_code=502)
        return {
            "transferred_count": len(teams),
            "removed_membership_count": joined_count,
            "added_membership_count": added_count
        }


user_deletion_service = UserDeletionService()
