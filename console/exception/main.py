# -*- coding: utf8 -*-
"""
  Created on 18/1/15.
"""
from console.utils.response import MessageResponse
from rest_framework.response import Response
from www.utils.return_message import general_message


class BusinessException(Exception):
    def __init__(self, response, *args, **kwargs):
        self.response = response

    def get_response(self):
        if self.response:
            return self.response
        else:
            return Response(general_message(10401, "failed", "无数据返回"), status=500)


class ResourceNotEnoughException(Exception):
    def __init__(self, message):
        super(ResourceNotEnoughException, self).__init__(message)


class AccountOverdueException(Exception):
    def __init__(self, message):
        super(AccountOverdueException, self).__init__(message)


class CallRegionAPIException(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super(CallRegionAPIException, self).__init__("Region api return code {0},error message {1}".format(code, message))


class ServiceHandleException(Exception):
    def __init__(self, msg, msg_show=None, status_code=400, error_code=None, bean=None, details=None):
        """
        :param msg: 错误信息(英文)
        :param msg_show: 错误信息(中文)
        :param status_code: http 状态码
        :param error_code: 错误码
        :param bean: 结构化对象信息
        :param details: 结构化错误详情
        """
        super(Exception, self).__init__(status_code, error_code, msg, msg_show)
        self.msg = msg
        self.msg_show = msg_show or self.msg
        self.status_code = status_code
        self.error_code = error_code or status_code
        self.bean = bean
        self.details = details

    @property
    def response(self):
        kwargs = {}
        if self.details is not None:
            kwargs["details"] = self.details
        return MessageResponse(
            self.msg,
            msg_show=self.msg_show,
            status_code=self.status_code,
            error_code=self.error_code,
            bean=self.bean,
            **kwargs
        )


class RegionNotFound(ServiceHandleException):
    """
    region not found exception
    """

    def __init__(self, msg):
        super(RegionNotFound, self).__init__("region not found", msg)


class AbortRequest(ServiceHandleException):
    """终止请求"""
    pass


class RecordNotFound(ServiceHandleException):
    """
    There is no corresponding record in the database
    """

    def __init__(self, msg):
        super(RecordNotFound, self).__init__(msg)


class RbdAppNotFound(ServiceHandleException):
    def __init__(self, msg):
        super(RbdAppNotFound, self).__init__(msg)


class InvalidEnvName(Exception):
    def __init__(self, msg="invlaid env name"):
        super(InvalidEnvName, self).__init__(msg)


class EnvAlreadyExist(Exception):
    def __init__(self, env_name=None):
        msg = "env name: {}; already exist.".format(env_name) if env_name else "env already exist"
        super(EnvAlreadyExist, self).__init__(msg)


class ServiceRelationAlreadyExist(Exception):
    def __init__(self):
        msg = "service relation already exist"
        super(ServiceRelationAlreadyExist, self).__init__(msg)


class InnerPortNotFound(Exception):
    def __init__(self):
        super(InnerPortNotFound, self).__init__("inner port not found")


class ErrInvalidVolume(Exception):
    def __init__(self, msg):
        super(ErrInvalidVolume, self).__init__(msg)


class ErrDepVolumeNotFound(Exception):
    def __init__(self, dep_service_id, dep_vol_name):
        msg = "dep service id: {}; volume name: {}; dep volume not found".format(dep_service_id, dep_vol_name)
        super(ErrDepVolumeNotFound, self).__init__(msg)


class ErrPluginAlreadyInstalled(Exception):
    def __init__(self, msg):
        super(ErrPluginAlreadyInstalled, self).__init__(msg)


class ErrDoNotSupportMultiDomain(Exception):
    def __init__(self, msg):
        super(ErrDoNotSupportMultiDomain, self).__init__(msg)


class MarketAppLost(ServiceHandleException):
    def __init__(self, msg):
        super(MarketAppLost, self).__init__(msg)


class CheckThirdpartEndpointFailed(ServiceHandleException):
    def __init__(self, msg="check endpoint failed", msg_show="校验实例地址失败"):
        super(CheckThirdpartEndpointFailed, self).__init__(msg=msg, msg_show=msg_show, status_code=500)


class ExportAppError(ServiceHandleException):
    def __init__(self, msg="export error", msg_show="导出失败", status_code=500):
        super(ExportAppError, self).__init__(msg, msg_show, status_code)


class NoPermissionsError(ServiceHandleException):
    def __init__(self, msg="no permissions ", msg_show="没有操作权限", status_code=403, error_code=10402):
        super(NoPermissionsError, self).__init__(msg, msg_show, status_code, error_code)


class StoreNoPermissionsError(ServiceHandleException):
    def __init__(self, bean=None):
        super(StoreNoPermissionsError, self).__init__(
            msg="no store permissions", msg_show="没有云应用商店操作权限,去认证", status_code=403, error_code=10407)
        self.bean = bean

    @property
    def response(self):
        return MessageResponse(
            self.msg, msg_show=self.msg_show, status_code=self.status_code, error_code=self.error_code, bean=self.bean)


class ErrVolumePath(ServiceHandleException):
    def __init__(self, msg="path error", msg_show="路径错误", status_code=412):
        super(ErrVolumePath, self).__init__(msg, msg_show, status_code)


class ErrInsufficientResource(ServiceHandleException):
    pass


class ErrClusterLackOfMemory(ErrInsufficientResource):
    def __init__(self):
        super(ErrClusterLackOfMemory, self).__init__("cluster lack of memory")
        self.msg_show = "集群可用资源不足，请联系集群管理员"
        self.status_code = 412
        self.error_code = 10406


class ErrTenantLackOfMemory(ErrInsufficientResource):
    def __init__(self):
        super(ErrTenantLackOfMemory, self).__init__(
            "tenant lack of memory",
            msg_show="团队在当前集群的内存总限额不足，无法完成本次操作。请减少组件的内存配置或副本数，"
            "或联系企业管理员在「项目/团队管理 → 资源限额」中提高内存总限额后重试。",
            status_code=412,
            error_code=10413)


class ErrClusterAuthLackOfMemory(ErrInsufficientResource):
    def __init__(self):
        super(ErrClusterAuthLackOfMemory, self).__init__("cluster lack of memory")
        self.msg_show = "集群授权内存不足，请联系集群管理员"
        self.status_code = 412
        self.error_code = 10414


class ErrClusterAuthLackOfNode(ErrInsufficientResource):
    def __init__(self):
        super(ErrClusterAuthLackOfNode, self).__init__("cluster lack of node")
        self.msg_show = "集群授权节点不足，请联系集群管理员"
        self.status_code = 412
        self.error_code = 10415


class ErrClusterAuthLackOfLicense(ErrInsufficientResource):
    def __init__(self):
        super(ErrClusterAuthLackOfLicense, self).__init__("cluster lack of license")
        self.msg_show = "集群暂未授权，请联系集群管理员"
        self.status_code = 412
        self.error_code = 10416


class ErrClusterAuthLackOfLicenseExpire(ErrInsufficientResource):
    def __init__(self):
        super(ErrClusterAuthLackOfLicenseExpire, self).__init__("cluster lack of license")
        self.msg_show = "集群授权已过期，请联系集群管理员"
        self.status_code = 412
        self.error_code = 10417


class ErrTenantLackOfCPU(ErrInsufficientResource):
    def __init__(self):
        super(ErrTenantLackOfCPU, self).__init__(
            "tenant lack of cpu",
            msg_show="团队在当前集群的 CPU 总限额不足，无法完成本次操作。请减少组件的 CPU 配置或副本数，"
            "或联系企业管理员在「项目/团队管理 → 资源限额」中提高 CPU 总限额后重试。",
            status_code=412,
            error_code=10418)


class ErrTenantQuotaCPULack(ErrInsufficientResource):
    def __init__(self):
        super(ErrTenantQuotaCPULack, self).__init__(
            "tenant quota lack of cpu",
            msg_show="组件启动所需的 CPU（含容器默认限额）超过团队在当前集群的剩余配额，无法启动。请调整组件的 CPU 配置或副本数，"
            "或联系企业管理员提高该集群的团队 CPU 资源限额后重试。",
            status_code=412,
            error_code=10419)


class ErrTenantQuotaMemoryLack(ErrInsufficientResource):
    def __init__(self):
        super(ErrTenantQuotaMemoryLack, self).__init__(
            "tenant quota lack of memory",
            msg_show="组件启动所需的内存（含容器默认限额）超过团队在当前集群的剩余配额，无法启动。请调整组件的内存配置或副本数，"
            "或联系企业管理员提高该集群的团队内存资源限额后重试。",
            status_code=412,
            error_code=10420)
