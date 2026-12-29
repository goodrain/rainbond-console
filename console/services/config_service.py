# -*- coding: utf-8 -*-
import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from django.conf import settings
from django.db import IntegrityError
from console.exception.exceptions import ConfigExistError
from console.models.main import ConsoleSysConfig, OAuthServices
from console.repositories.oauth_repo import oauth_user_repo
from console.repositories.user_repo import user_repo
from console.services.enterprise_services import enterprise_services
from console.utils.oauth.oauth_types import (NoSupportOAuthType, get_oauth_instance)
from console.services.oauth_identity_config import is_identity_type, serialize_identity_service
from goodrain_web.custom_config import custom_config as custom_settings
from console.enum.system_config import ConfigKeyEnum
from console.utils.offline import is_cloud_market_disabled

logger = logging.getLogger("default")


class ConfigService(object):
    def __init__(self) -> None:
        self.base_cfg_keys: List[str] = []
        self.cfg_keys: Any = None
        self.cfg_keys_value: Any = None
        self.base_cfg_keys_value: Any = None
        self.enterprise_id = ""

    def init_base_config_value(self) -> None:
        # no need
        pass

    @property
    def initialization_or_get_config(self) -> Dict[str, Any]:
        self.init_base_config_value()
        rst_datas: Dict[str, Any] = {}
        config_keys = list(dict.fromkeys(self.base_cfg_keys + self.cfg_keys))
        configs_by_key = {
            config.key: config for config in ConsoleSysConfig.objects.filter(key__in=config_keys)
        }
        for key in self.base_cfg_keys:
            tar_key = configs_by_key.get(key)
            if not tar_key:
                enable = self.base_cfg_keys_value[key]["enable"]
                value = self.base_cfg_keys_value[key]["value"]
                desc = self.base_cfg_keys_value[key]["desc"]
                config_type = "string"
                if isinstance(value, (dict, list)):
                    config_type = "json"
                rst_key = self._add_config_or_get_existing(
                    key=key, default_value=value, type=config_type, enable=enable, desc=desc)
                configs_by_key[key] = rst_key

                value = rst_key.value
                enable = rst_key.enable
                rst_data = {key.lower(): {"enable": enable, "value": value}}
                rst_datas.update(rst_data)
            else:
                if tar_key.type == "json":
                    rst_value = eval(repr(tar_key.value))
                else:
                    rst_value = tar_key.value
                rst_data = {key.lower(): {"enable": tar_key.enable, "value": rst_value}}
                rst_datas.update(rst_data)
                rst_datas[key.lower()] = {"enable": tar_key.enable, "value": self.base_cfg_keys_value[key]["value"]}

        for key in self.cfg_keys:
            tar_key = configs_by_key.get(key)
            if not tar_key:
                enable = self.cfg_keys_value[key]["enable"]
                value = self.cfg_keys_value[key]["value"]
                desc = self.cfg_keys_value[key]["desc"]
                config_type = "string"
                if isinstance(value, (dict, list)):
                    config_type = "json"
                rst_key = self._add_config_or_get_existing(
                    key=key, default_value=value, type=config_type, enable=enable, desc=desc)
                configs_by_key[key] = rst_key

                value = rst_key.value
                enable = rst_key.enable
                rst_data = {key.lower(): {"enable": enable, "value": value}}
                rst_datas.update(rst_data)
            else:
                if tar_key.type == "json":
                    # NOTE: potential latent None-bug — ConsoleSysConfig.value is
                    # nullable; eval(None) would also fail at runtime if value is None.
                    rst_value = eval(tar_key.value)  # type: ignore[arg-type]
                else:
                    rst_value = tar_key.value
                rst_data = {key.lower(): {"enable": tar_key.enable, "value": rst_value}}
                rst_datas.update(rst_data)

        if os.getenv("IS_ENTERPRISE_EDITION", False):
            rst_datas["enterprise_edition"] = {"enable": True, "value": "true"}

        rst_datas["default_market_url"] = os.getenv("DEFAULT_APP_MARKET_URL", "")
        rst_datas["disable_logo"] = True if os.getenv("DISABLE_LOGO") == "true" else False
        cloud_market_disabled = is_cloud_market_disabled()
        rst_datas["disable_cloud_market"] = cloud_market_disabled
        if cloud_market_disabled and "cloud_market" in rst_datas:
            rst_datas["cloud_market"] = {"enable": False, "value": None}

        # 添加自定义字段，直接将每个字段展开到顶级
        custom_fields = self.get_custom_fields()
        for field in custom_fields:
            rst_datas[field['key']] = {"enable": field.get("enable", True), "value": field['value']}

        return rst_datas

    def _add_config_or_get_existing(self, key: str, default_value: Any, type: str, enable: bool,
                                    desc: str) -> ConsoleSysConfig:
        try:
            return self.add_config(key=key, default_value=default_value, type=type, enable=enable, desc=desc)
        except ConfigExistError:
            config = self.get_config_by_key(key)
            if config is None:
                raise
            return config

    def update_config(self, key: str, value: dict) -> Dict[str, Any]:
        return self.update_config_by_key(key, value)

    def delete_config(self, key: str) -> Dict[str, Any]:
        return self.delete_config_by_key(key)

    def add_config(self, key: str, default_value: Any, type: str, enable: bool = True,
                   desc: str = "") -> ConsoleSysConfig:
        if ConsoleSysConfig.objects.filter(key=key).exists():
            raise ConfigExistError("配置{}已存在".format(key))

        create_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        try:
            config = ConsoleSysConfig.objects.create(
                key=key,
                type=type,
                value=default_value,
                desc=desc,
                create_time=create_time,
                enable=enable,
                enterprise_id=self.enterprise_id)
        except IntegrityError as exc:
            try:
                return ConsoleSysConfig.objects.get(key=key)
            except ConsoleSysConfig.DoesNotExist:
                raise exc
        custom_settings.reload()
        return config

    def get_config_by_key(self, key: str) -> Optional[ConsoleSysConfig]:
        try:
            return ConsoleSysConfig.objects.get(key=key)
        except ConsoleSysConfig.DoesNotExist:
            return None

    def update_config_by_key(self, key: str, data: dict) -> Dict[str, Any]:
        enable = data["enable"]
        value = data["value"]
        if key in self.base_cfg_keys:
            return self.update_config_enable_status(key, enable)
        if enable:
            self.update_config_enable_status(key, enable)
            config = self.update_config_value(key, value)
        else:
            config = self.update_config_enable_status(key, enable)
        return config

    def update_config_enable_status(self, key: str, enable: bool) -> Dict[str, Any]:
        self.init_base_config_value()
        ConsoleSysConfig.objects.filter(key=key).update(enable=enable)
        config = ConsoleSysConfig.objects.get(key=key)
        if key in self.base_cfg_keys:
            return {key.lower(): {"enable": enable, "value": self.base_cfg_keys_value[key]["value"]}}
        # NOTE: potential latent None-bug — config.value is nullable; eval(None) would
        # also fail at runtime if a "json" config has a None value.
        value = eval(config.value) if config.type == "json" else config.value  # type: ignore[arg-type]
        return {key.lower(): {"enable": enable, "value": value}}

    def update_config_value(self, key: str, value: Any) -> Dict[str, Any]:
        config = ConsoleSysConfig.objects.get(key=key)
        config.value = value
        if isinstance(value, (dict, list)):
            type = "json"
        else:
            type = "string"
        config.type = type
        config.save()
        return {key.lower(): {"enable": True, "value": config.value}}

    def delete_config_by_key(self, key: str) -> Dict[str, Any]:
        rst = ConsoleSysConfig.objects.get(key=key)
        rst.enable = self.cfg_keys_value[key]["enable"]
        rst.value = self.cfg_keys_value[key]["value"]
        rst.desc = self.cfg_keys_value[key]["desc"]
        if isinstance(rst.value, (dict, list)):
            rst.type = "json"
        else:
            rst.type = "string"
        rst.save()
        return {key.lower(): {"enable": rst.enable, "value": rst.value}}

    def save_custom_fields(self, fields_dict: dict) -> None:
        """
        保存自定义字段，每个字段单独存储一条记录
        fields_dict: {'field_key': {'value': 'xxx', 'type': 'string'}, ...}
        直接使用字段名的大写作为 key
        """
        from datetime import datetime

        # 获取现有的所有自定义字段的 key（通过 desc 标识）
        existing_configs = ConsoleSysConfig.objects.filter(
            desc__startswith='自定义字段:',
            enterprise_id=self.enterprise_id
        )
        existing_keys = {config.key for config in existing_configs}

        # 保存或更新每个字段
        current_keys = set()
        for field_key, field_data in fields_dict.items():
            # 直接使用字段名的大写作为 key
            config_key = field_key.upper()
            current_keys.add(config_key)

            # 直接使用 value 和 type
            field_value = field_data['value']
            field_type = field_data['type']

            # 如果是 bool 类型，enable 使用字段值；否则始终为 True
            if field_type == 'bool':
                enable_value = str(field_value).lower() in ('true', '1')
            else:
                enable_value = True

            # 更新或创建配置
            # 注意：key 字段有唯一索引，所以必须先检查是否存在
            try:
                obj = ConsoleSysConfig.objects.get(key=config_key)
                # 如果存在，更新值
                obj.type = field_type
                obj.value = str(field_value)
                obj.desc = f'自定义字段: {field_key}'
                obj.enable = enable_value
                obj.enterprise_id = self.enterprise_id
                obj.save()
            except ConsoleSysConfig.DoesNotExist:
                # 如果不存在，创建新记录
                ConsoleSysConfig.objects.create(
                    key=config_key,
                    type=field_type,
                    value=str(field_value),
                    desc=f'自定义字段: {field_key}',
                    enable=enable_value,
                    enterprise_id=self.enterprise_id,
                    create_time=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                )

        # 删除不再存在的字段
        keys_to_delete = existing_keys - current_keys
        if keys_to_delete:
            ConsoleSysConfig.objects.filter(
                key__in=keys_to_delete,
                enterprise_id=self.enterprise_id
            ).delete()

    def get_custom_fields(self) -> List[Dict[str, Any]]:
        """
        获取所有自定义字段
        返回: [{'key': 'xxx', 'value': 'xxx', 'type': 'string'}, ...]
        """
        # 通过 desc 标识查找自定义字段
        # 如果有 enterprise_id 则按企业查询，否则查询所有
        if self.enterprise_id:
            configs = ConsoleSysConfig.objects.filter(
                desc__startswith='自定义字段:',
                enterprise_id=self.enterprise_id,
            )
        else:
            configs = ConsoleSysConfig.objects.filter(
                desc__startswith='自定义字段:'
            )

        result: List[Dict[str, Any]] = []
        for config in configs:
            # 从 desc 中提取原始字段名
            # NOTE: invariant — configs filtered by desc__startswith, so desc is non-None.
            original_key = config.desc.replace('自定义字段: ', '')  # type: ignore[union-attr]

            result.append({
                'key': original_key,
                'value': config.value,
                'type': config.type,
                'enable': config.enable
            })

        return result


class EnterpriseConfigService(ConfigService):
    def __init__(self, eid: str, user_id: Optional[str] = None) -> None:
        super(EnterpriseConfigService, self).__init__()
        self.enterprise_id = eid
        self.user_id = user_id
        self.base_cfg_keys = ["OAUTH_SERVICES"]
        self.cfg_keys = [
            "APPSTORE_IMAGE_HUB", "GLOBAL_IMAGE_REGISTRY", "NEWBIE_GUIDE", "EXPORT_APP", "CLOUD_MARKET",
            "OBJECT_STORAGE", "AUTO_SSL", "TITLE", "LOGO", "FAVICON", "LOGIN_IMAGE", "DOCUMENT",
            "OFFICIAL_DEMO", "VISUAL_MONITOR", "CAPTCHA_CODE", "HEADER_COLOR", "HEADER_WRITING_COLOR",
            "SIDEBAR_COLOR", "SIDEBAR_WRITING_COLOR", "FOOTER", "SHADOW", "SHOW_K8S", "SHOW_LANGUE",
            ConfigKeyEnum.SECURITY_RESTRICTIONS.name,
        ]
        self.cfg_keys_value = {
            "APPSTORE_IMAGE_HUB": {
                "value": {
                    "hub_user": None,
                    "hub_url": None,
                    "namespace": None,
                    "hub_password": None
                },
                "desc": "AppStore镜像仓库配置",
                "enable": False
            },
            "GLOBAL_IMAGE_REGISTRY": {
                "value": None,
                "desc": "全局容器镜像仓库开关",
                "enable": False
            },
            "NEWBIE_GUIDE": {
                "value": None,
                "desc": "开启/关闭新手引导",
                "enable": True
            },
            "EXPORT_APP": {
                "value": None,
                "desc": "开启/关闭导出应用",
                "enable": False
            },
            "CLOUD_MARKET": {
                "value": None,
                "desc": "开启/关闭云应用市场",
                "enable": True
            },
            "OBJECT_STORAGE": {
                "value": {
                    "provider": "",
                    "endpoint": "",
                    "access_key": "",
                    "secret_key": "",
                    "bucket_name": "",
                },
                "desc": "云端备份使用的对象存储信息",
                "enable": False
            },
            "AUTO_SSL": {
                "value": None,
                "desc": "证书自动签发",
                "enable": False
            },
            "TITLE": {
                "value": "",
                "desc": "Rainbond web tile",
                "enable": True
            },
            "SHOW_K8S": {
                "value": "",
                "desc": "是否显示k8s",
                "enable": True
            },
            "SHOW_LANGUE": {
                "value": "",
                "desc": "是否显示语言",
                "enable": True
            },
            "LOGO": {
                "value": None,
                "desc": "Rainbond Logo url",
                "enable": True
            },
            "FAVICON": {
                "value": None,
                "desc": "Rainbond web favicon url",
                "enable": True
            },
            "LOGIN_IMAGE": {
                "value": None,
                "desc": "Rainbond web login_image url",
                "enable": True
            },
            "DOCUMENT": {
                "value": {
                    "platform_url": "https://www.rainbond.com/",
                },
                "desc": "开启/关闭文档",
                "enable": True if os.getenv("DISABLE_LOGO") != "true" else False
            },
            "OFFICIAL_DEMO": {
                "value": None,
                "desc": "开启/关闭官方Demo",
                "enable": True
            },
            "VISUAL_MONITOR": {
                "value": {
                    "home_url": "",
                    "cluster_monitor_suffix": "/d/cluster/ji-qun-jian-kong-ke-shi-hua",
                    "node_monitor_suffix": "/d/node/jie-dian-jian-kong-ke-shi-hua",
                    "component_monitor_suffix": "/d/component/zu-jian-jian-kong-ke-shi-hua",
                    "slo_monitor_suffix": "/d/service/fu-wu-jian-kong-ke-shi-hua",
                    "application_monitor": "",
                    "system_monitor": "",
                },
                "desc": "可视化监控配置(链接外部监控)",
                "enable": False
            },
            "CAPTCHA_CODE": {
                "value": None,
                "desc": "开启/关闭登录验证码",
                "enable": False
            },
            "HEADER_COLOR": {
                "value": "",
                "desc": "头部颜色配置",
                "enable": True
            },
            "HEADER_WRITING_COLOR": {
                "value": "",
                "desc": "头部文字颜色配置",
                "enable": True
            },
            "SIDEBAR_COLOR": {
                "value": "",
                "desc": "侧边栏颜色配置",
                "enable": True
            },
            "SIDEBAR_WRITING_COLOR": {
                "value": "",
                "desc": "侧边栏文字颜色配置",
                "enable": True
            },
            "FOOTER": {
                "value": "",
                "desc": "footer",
                "enable": True
            },
            "SHADOW": {
                "value": None,
                "desc": "控制阴影",
                "enable": True
            },
            ConfigKeyEnum.SECURITY_RESTRICTIONS.name: {
                "value": None,
                "desc": "是否启用安全限制，默认不启用",
                "enable": False
            },
        }

    def init_base_config_value(self) -> None:
        self.base_cfg_keys_value = {
            "OAUTH_SERVICES": {
                "value": self.get_oauth_services(),
                "desc": "开启/关闭OAuthServices功能",
                "enable": False
            },
        }

    def get_oauth_services(self) -> List[Dict[str, Any]]:
        rst: List[Dict[str, Any]] = []
        enterprise = enterprise_services.get_enterprise_by_enterprise_id(self.enterprise_id)
        # NOTE: invariant — get_enterprise_by_enterprise_id defaults exception=True,
        # so it raises rather than returning None.
        eid = enterprise.enterprise_id  # type: ignore[union-attr]
        # 先查询公共服务
        oauth_services = OAuthServices.objects.filter(eid=eid, is_deleted=False, enable=True, system=True)
        # 再查询用户私有服务
        # NOTE: self.user_id may be None (Django filters user_id IS NULL); preserved as-is.
        private_services = OAuthServices.objects.filter(
            eid=eid, is_deleted=False, enable=True, system=False, user_id=self.user_id)  # type: ignore[misc]
        # 合并查询结果
        oauth_services = oauth_services | private_services
        svc_ids = [svc.ID for svc in oauth_services]
        # NOTE: self.user_id may be None but get_by_oauths_user_id expects str; preserved.
        user_oauth_list = oauth_user_repo.get_by_oauths_user_id(svc_ids, self.user_id)  # type: ignore[arg-type]
        user_oauth_dict = {uol.service_id: uol for uol in user_oauth_list}
        if oauth_services:
            for oauth_service in oauth_services:
                if is_identity_type(oauth_service.oauth_type):
                    if oauth_service.system and oauth_service.is_console:
                        rst.append(serialize_identity_service(oauth_service))
                    continue
                try:
                    api = get_oauth_instance(oauth_service.oauth_type, oauth_service, None)
                    authorize_url = api.get_authorize_url()
                    user_oauth = user_oauth_dict.get(oauth_service.ID)
                    rst.append({
                        "service_id": oauth_service.ID,
                        "enable": oauth_service.enable,
                        "name": oauth_service.name,
                        "oauth_type": oauth_service.oauth_type,
                        "is_console": oauth_service.is_console,
                        "home_url": oauth_service.home_url,
                        "eid": oauth_service.eid,
                        "is_auto_login": oauth_service.is_auto_login,
                        "is_git": oauth_service.is_git,
                        "authorize_url": authorize_url,
                        "is_authenticated": user_oauth.is_authenticated if user_oauth else False,
                        "is_expired": user_oauth.is_expired if user_oauth else False,
                    })
                except NoSupportOAuthType:
                    continue
        return rst

    def get_cloud_obj_storage_info(self) -> Any:
        cloud_obj_storage_info = self.get_config_by_key("OBJECT_STORAGE")
        if not cloud_obj_storage_info or not cloud_obj_storage_info.enable:
            return None
        # NOTE: potential latent None-bug — value is nullable even when enable is True.
        return eval(cloud_obj_storage_info.value)  # type: ignore[arg-type]

    def get_auto_ssl_info(self) -> Any:
        auto_ssl_config = self.get_config_by_key("AUTO_SSL")
        if not auto_ssl_config or not auto_ssl_config.enable:
            return None
        # NOTE: potential latent None-bug — value is nullable even when enable is True.
        return eval(auto_ssl_config.value)  # type: ignore[arg-type]


class PlatformConfigService(ConfigService):
    def __init__(self) -> None:
        super(PlatformConfigService, self).__init__()
        self.base_cfg_keys = ["IS_PUBLIC", "MARKET_URL", "ENTERPRISE_CENTER_OAUTH", "VERSION", "IS_USER_REGISTER"]
        if not os.getenv('IS_PUBLIC', False):
            self.base_cfg_keys.append("OAUTH_SERVICES")

        self.cfg_keys = [
            "TITLE",
            "LOGO",
            "LOGIN_IMAGE",
            "FAVICON",
            "IS_REGIST",
            "IS_ALARM",
            "DOCUMENT",
            "OFFICIAL_DEMO",
            "CAPTCHA_CODE",
            "HEADER_COLOR",
            "HEADER_WRITING_COLOR",
            "SIDEBAR_COLOR",
            "SIDEBAR_WRITING_COLOR",
            "FOOTER",
            "SHADOW",
            ConfigKeyEnum.ENTERPRISE_EDITION.name,
            ConfigKeyEnum.SECURITY_RESTRICTIONS.name,
        ]
        self.cfg_keys_value = {
            "TITLE": {
                "value": "",
                "desc": "Rainbond web tile",
                "enable": True
            },
            "LOGO": {
                "value": None,
                "desc": "Rainbond Logo url",
                "enable": True
            },
            "FAVICON": {
                "value": None,
                "desc": "Rainbond web favicon url",
                "enable": True
            },
            "LOGIN_IMAGE": {
                "value": None,
                "desc": "Rainbond web login_image url",
                "enable": True
            },
            "DOCUMENT": {
                "value": {
                    "platform_url": "https://www.rainbond.com/",
                },
                "desc": "开启/关闭文档",
                "enable": True if os.getenv("DISABLE_LOGO") != "true" else False
            },
            "OFFICIAL_DEMO": {
                "value": None,
                "desc": "开启/关闭官方Demo",
                "enable": True
            },
            "IS_REGIST": {
                "value": None,
                "desc": "是否允许注册",
                "enable": True
            },
            "IS_ALARM": {
                "value": None,
                "desc": "是否展示报警",
                "enable": False
            },
            ConfigKeyEnum.ENTERPRISE_EDITION.name: {
                "value": "true",
                "desc": "是否是企业版",
                "enable": True
            },
            "CAPTCHA_CODE": {
                "value": None,
                "desc": "开启/关闭登录验证码",
                "enable": False
            },
            "HEADER_COLOR": {
                "value": "",
                "desc": "头部颜色配置",
                "enable": True
            },
            "HEADER_WRITING_COLOR": {
                "value": "",
                "desc": "头部文字颜色配置",
                "enable": True
            },
            "SIDEBAR_COLOR": {
                "value": "",
                "desc": "侧边栏颜色配置",
                "enable": True
            },
            "SIDEBAR_WRITING_COLOR": {
                "value": "",
                "desc": "侧边栏文字颜色配置",
                "enable": True
            },
            "FOOTER": {
                "value": "",
                "desc": "footer",
                "enable": True
            },
            "SHADOW": {
                "value": None,
                "desc": "控制阴影",
                "enable": True
            },
            ConfigKeyEnum.SECURITY_RESTRICTIONS.name: {
                "value": None,
                "desc": "是否启用安全限制，默认不启用",
                "enable": False
            },
        }

    def init_base_config_value(self) -> None:
        self.base_cfg_keys_value = {
            "IS_PUBLIC": {
                "value": os.getenv('IS_PUBLIC', False),
                "desc": "是否是Cloud",
                "enable": True
            },
            "MARKET_URL": {
                "value": os.getenv('GOODRAIN_APP_API', settings.APP_SERVICE_API["url"]),
                "desc": "商店路由",
                "enable": True
            },
            "ENTERPRISE_CENTER_OAUTH": {
                "value": self.get_enterprise_center_oauth(),
                "desc": "enterprise center oauth 配置",
                "enable": True
            },
            "VERSION": {
                "value": os.getenv("RELEASE_DESC", "public-cloud"),
                "desc": "平台版本",
                "enable": True
            },
            "IS_USER_REGISTER": {
                "value": self.is_user_register(),
                "desc": "开启/关闭OAuthServices功能",
                "enable": True
            },
        }
        if not os.getenv('IS_PUBLIC', False):
            self.base_cfg_keys_value["OAUTH_SERVICES"] = {
                "value": self.get_all_oauth_service(),
                "desc": "开启/关闭OAuthServices功能",
                "enable": True
            }

    def get_enterprise_center_oauth(self) -> Optional[Dict[str, Any]]:
        try:
            oauth_service = OAuthServices.objects.get(is_deleted=False, enable=True, oauth_type="enterprisecenter", ID=1)
            pre_enterprise_center = os.getenv("PRE_ENTERPRISE_CENTER", None)
            if pre_enterprise_center:
                oauth_service = OAuthServices.objects.get(name=pre_enterprise_center, oauth_type="enterprisecenter")
        except OAuthServices.DoesNotExist:
            return None
        try:
            api = get_oauth_instance(oauth_service.oauth_type, oauth_service, None)
            authorize_url = api.get_authorize_url()
            return {
                "service_id": oauth_service.ID,
                "enable": oauth_service.enable,
                "name": oauth_service.name,
                "oauth_type": oauth_service.oauth_type,
                "is_console": oauth_service.is_console,
                "home_url": oauth_service.home_url,
                "eid": oauth_service.eid,
                "is_auto_login": oauth_service.is_auto_login,
                "is_git": oauth_service.is_git,
                "authorize_url": authorize_url,
            }
        except NoSupportOAuthType:
            return None

    def is_user_register(self) -> bool:
        if user_repo.get_all_users():
            return True
        return False

    def add_config_without_reload(self, key: str, default_value: Any, type: str,
                                  desc: str = "") -> ConsoleSysConfig:
        if not ConsoleSysConfig.objects.filter(key=key).exists():
            create_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            config = ConsoleSysConfig.objects.create(
                key=key, type=type, value=default_value, desc=desc, create_time=create_time, enterprise_id="")
            return config
        else:
            raise ConfigExistError("配置{}已存在".format(key))

    def get_all_oauth_service(self) -> List[Dict[str, Any]]:
        rst: List[Dict[str, Any]] = []
        oauth_services = OAuthServices.objects.filter(is_deleted=False, enable=True, system=True)
        if oauth_services:
            for oauth_service in oauth_services:
                if is_identity_type(oauth_service.oauth_type):
                    if oauth_service.system and oauth_service.is_console:
                        rst.append(serialize_identity_service(oauth_service))
                    continue
                try:
                    api = get_oauth_instance(oauth_service.oauth_type, oauth_service, None)
                    authorize_url = api.get_authorize_url()
                    rst.append({
                        "service_id": oauth_service.ID,
                        "enable": oauth_service.enable,
                        "name": oauth_service.name,
                        "oauth_type": oauth_service.oauth_type,
                        "is_console": oauth_service.is_console,
                        "home_url": oauth_service.home_url,
                        "eid": oauth_service.eid,
                        "is_auto_login": oauth_service.is_auto_login,
                        "is_git": oauth_service.is_git,
                        "authorize_url": authorize_url,
                    })
                except NoSupportOAuthType:
                    continue
        return rst


platform_config_service = PlatformConfigService()
