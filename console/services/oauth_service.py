# -*- coding: utf-8 -*-

import datetime
import logging
from typing import Any

from rest_framework.response import Response
from console.utils import jwt_issuer
from console.utils.jwt_issuer import issue_jwt
from django.db.transaction import atomic
from console.repositories.user_repo import user_repo
from console.repositories.oauth_repo import oauth_user_repo
from console.services.oauth_user_provisioning import provision_gitlab_user
from console.services.oauth_identity_accounts import IdentityError
from console.services.oauth_identity_config import is_identity_type

from console.services.enterprise_services import enterprise_services
from console.services.user_services import user_services
from console.login.jwt_manager import JwtManager

from www.models.main import Users

logger = logging.getLogger("default")


class OAuthService(object):
    pass


class OAuthUserService(object):
    @atomic
    def get_or_create_user_and_enterprise(self, oauth_user: Any) -> Users:
        try:
            user = user_repo.get_enterprise_user_by_username(oauth_user.enterprise_id, oauth_user.name)
        except Users.DoesNotExist:
            user_info = dict()
            user_info["email"] = oauth_user.email
            user_info["nick_name"] = oauth_user.name
            user_info["phone"] = oauth_user.phone
            user_info["real_name"] = oauth_user.real_name
            user_info["is_active"] = 1
            password = "goodrain"
            user_info["enterprise_center_user_id"] = oauth_user.id
            user = Users(**user_info)
            user.set_password(password)
            user.save()
        enterprise = enterprise_services.get_enterprise_by_enterprise_id(oauth_user.enterprise_id)
        if not enterprise:
            enterprise = enterprise_services.create_oauth_enterprise(oauth_user.enterprise_domain, oauth_user.enterprise_name,
                                                                     oauth_user.enterprise_id)
            user_services.make_user_as_admin_for_enterprise(
                user.user_id, enterprise.enterprise_id  # type: ignore[arg-type]
            )  # type: ignore[arg-type]  # NOTE: user.user_id is int on Users model, signature expects str
        user.enterprise_id = enterprise.enterprise_id
        user.save()
        return user

    def set_oauth_user_relation(
        self,
        api: Any,
        oauth_service: Any,
        oauth_user: Any,
        access_token: str,
        refresh_token: str,
        code: str,
        user: Any = None,
    ) -> Response:
        if is_identity_type(oauth_service.oauth_type):
            raise IdentityError("invalid_flow")
        if getattr(oauth_service, "auto_create_user", False) is True:
            login_user = provision_gitlab_user(oauth_service.ID, oauth_user, access_token, refresh_token, code)
            token = issue_jwt(login_user)
            # Third.js owns the JS-readable cookie consumed by SecurityLayout, as in ordinary login.
            JwtManager().set(token, login_user.user_id)
            return Response({"data": {"bean": {"token": token}}}, status=200)
        oauth_user.id = str(oauth_user.id)
        local_user_by_email = None
        if oauth_user.email:
            try:
                local_user_by_email = user_repo.get_user_by_email(oauth_user.email)
                if local_user_by_email:
                    logger.info(f"Found existing local user by email {oauth_user.email}: {local_user_by_email.user_id}")
                else:
                    logger.info(f"No local user found with email {oauth_user.email}")
            except Exception as e:
                logger.warning(f"Error finding user by email {oauth_user.email}: {e}")

        effective_user = user if user else local_user_by_email
        if api.is_communication_oauth():
            logger.debug(oauth_user.name)
            if not user:
                user = local_user_by_email
        authenticated_user = oauth_user_repo.user_oauth_exists(service_id=oauth_service.ID, oauth_user_id=oauth_user.id)
        if authenticated_user is not None:
            authenticated_user.oauth_user_id = oauth_user.id
            authenticated_user.oauth_user_name = oauth_user.name
            authenticated_user.oauth_user_email = oauth_user.email
            authenticated_user.access_token = access_token
            authenticated_user.refresh_token = refresh_token
            authenticated_user.code = code
            login_user_to_use = None
            if authenticated_user.user_id is not None:
                try:
                    login_user_to_use = user_repo.get_by_user_id(
                        authenticated_user.user_id  # type: ignore[arg-type]
                    )  # type: ignore[arg-type]  # NOTE: authenticated_user.user_id is int on model, get_by_user_id expects str
                except Users.DoesNotExist:
                    logger.error(
                        f"OAuth record {authenticated_user.id} linked to non-existent "  # type: ignore[attr-defined]
                        f"user_id {authenticated_user.user_id}"
                        # NOTE: UserOAuthServices.id not declared (auto PK); runtime attr exists via Django
                    )  # type: ignore[attr-defined]
            elif effective_user:
                logger.info((f"Linking existing OAuth record {authenticated_user.ID} to user {effective_user.user_id} found by "
                             f"email/passed."))  # 将 .id 修改为 .ID
                authenticated_user.user_id = effective_user.user_id
                login_user_to_use = effective_user

            authenticated_user.save()

            if login_user_to_use:
                token = issue_jwt(login_user_to_use)
                response = Response({"data": {"bean": {"token": token}}}, status=200)
                if jwt_issuer.JWT_AUTH_COOKIE:
                    # 设置10年过期时间，相当于永久
                    expiration = (datetime.datetime.now() + datetime.timedelta(days=3650))
                    response.set_cookie(jwt_issuer.JWT_AUTH_COOKIE, token, expires=expiration)
                jwt_manager = JwtManager()
                jwt_manager.set(token, login_user_to_use.user_id)
                return response

            else:
                rst = {
                    "oauth_user_name": oauth_user.name,
                    "oauth_user_id": oauth_user.id,
                    "oauth_user_email": oauth_user.email,
                    "service_id": authenticated_user.service_id,
                    "oauth_type": oauth_service.oauth_type,
                    "is_authenticated": authenticated_user.is_authenticated,
                    "code": code,
                }
                msg = "user is not authenticated"
                return Response({"data": {"bean": {"result": rst, "msg": msg}}}, status=200)
        else:
            user_id_to_save = effective_user.user_id if effective_user else None
            logger.info(f"Creating new OAuth record for oauth_user_id {oauth_user.id}. Linking to user_id: {user_id_to_save}")
            usr = oauth_user_repo.save_oauth(
                oauth_user_id=oauth_user.id,
                oauth_user_name=oauth_user.name,
                oauth_user_email=oauth_user.email,
                user_id=user_id_to_save,
                code=code,
                service_id=oauth_service.ID,
                access_token=access_token,
                refresh_token=refresh_token,
                is_authenticated=True,
                is_expired=False,
            )
            if effective_user:
                # 如果关联了用户 (传入或通过邮箱找到)，执行登录
                token = issue_jwt(effective_user)
                response = Response({"data": {"bean": {"token": token}}}, status=200)
                if jwt_issuer.JWT_AUTH_COOKIE:
                    # 设置10年过期时间，相当于永久，并添加 httponly
                    expiration = (datetime.datetime.now() + datetime.timedelta(days=3650))
                    response.set_cookie(jwt_issuer.JWT_AUTH_COOKIE, token, expires=expiration, httponly=True)
                jwt_manager = JwtManager()
                jwt_manager.set(token, effective_user.user_id)
                return response
            else:
                # 未找到匹配用户，返回未认证（引导绑定/注册）
                rst = {
                    "oauth_user_name": usr.
                    # NOTE: save_oauth returns Optional but caller logic guarantees non-None here
                    oauth_user_name,  # type: ignore[union-attr]
                    "oauth_user_id":
                    usr.oauth_user_id,  # type: ignore[union-attr]  # NOTE: same — usr is non-None in this branch
                    "oauth_user_email":
                    usr.oauth_user_email,  # type: ignore[union-attr]  # NOTE: same — usr is non-None in this branch
                    "service_id": usr.service_id,  # type: ignore[union-attr]  # NOTE: same — usr is non-None in this branch
                    "oauth_type": oauth_service.oauth_type,
                    "is_authenticated":
                    usr.is_authenticated,  # type: ignore[union-attr]  # NOTE: same — usr is non-None in this branch
                    "code": code,
                }
                msg = "user is not authenticated"
                return Response({"data": {"bean": {"result": rst, "msg": msg}}}, status=200)


oauth_sev_user_service = OAuthUserService()
oauth_sev_service = OAuthService()
