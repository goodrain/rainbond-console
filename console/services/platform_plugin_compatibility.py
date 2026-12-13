"""One authoritative guard for platform plugin installation and upgrades."""
import os

from console.exception.main import ServiceHandleException
from console.utils.platform_version import compatibility
from www.apiclient.regionapi import RegionInvokeApi

region_api = RegionInvokeApi()


def minimum_from_template(template):
    plugin = template.get("platform_plugin") if isinstance(template, dict) else None
    return plugin.get("min_rainbond_version") if isinstance(plugin, dict) else None


def platform_versions(enterprise_id, region_name):
    current = os.getenv("RELEASE_DESC", "")
    try:
        response, body = region_api.get_enterprise_api_version_v2(enterprise_id, region=region_name, timeout=3, retries=0)
        regional = body.get("raw", "") if response.get("status") == 200 and isinstance(body, dict) else ""
    except Exception:
        regional = ""
    return current, regional


def check_template(template, enterprise_id, region_name):
    minimum = minimum_from_template(template)
    versions = platform_versions(enterprise_id, region_name) if minimum else (os.getenv("RELEASE_DESC", ""), "")
    return compatibility(minimum, *versions)


def ensure_compatible(template, enterprise_id, region_name):
    result = check_template(template, enterprise_id, region_name)
    if not result["compatible"]:
        raise ServiceHandleException(msg="platform plugin Rainbond version requirement not met",
                                     msg_show=result["message"],
                                     status_code=412,
                                     error_code="platform_plugin_version_incompatible",
                                     bean={"platform_compatibility": result})
    return result
