"""Minimum platform versions use SemVer precedence, including prereleases."""
import re

VERSION = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
                     r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
                     r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$")
BUILD_DESCRIPTION = re.compile(r"-[a-fA-F0-9]{7,40}-[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{2}$")


def normalize_minimum(value):
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > 128:
        raise ValueError("最低 Rainbond 版本格式不正确，请填写例如 6.11.0 或 6.11.0-dev.1")
    value = value.strip()
    if not value:
        return ""
    release, separator, build = value.removeprefix("v").partition("+")
    value = release.removesuffix("-release") + separator + build
    match = VERSION.fullmatch(value)
    if not match or any(part.isdigit() and len(part) > 1 and part.startswith("0")
                        for part in (match.group(4) or "").split(".")):
        raise ValueError("最低 Rainbond 版本格式不正确，请填写例如 6.11.0 或 6.11.0-dev.1")
    return value


def _key(value):
    value = normalize_minimum(value)
    if not value:
        raise ValueError("unknown platform version")
    match = VERSION.fullmatch(value)
    prerelease = match.group(4)
    identifiers = tuple((0, int(part)) if part.isdigit() else (1, part) for part in prerelease.split(".")) if prerelease else ()
    return tuple(int(match.group(i)) for i in (1, 2, 3)) + (not bool(prerelease), identifiers)


def compatibility(minimum, console_version, region_version):
    result = {
        "min_rainbond_version": "",
        "current_rainbond_version": console_version if isinstance(console_version, str) else "",
        "region_rainbond_version": region_version if isinstance(region_version, str) else "",
        "compatible": True,
        "reason": "",
        "message": "",
    }
    try:
        minimum = normalize_minimum(minimum)
    except ValueError as error:
        result.update(compatible=False, reason="platform_version_requirement_invalid", message=str(error))
        return result
    result["min_rainbond_version"] = minimum
    if not minimum:
        return result
    for label, value in (("控制台", console_version), ("目标集群", region_version)):
        try:
            # release-v6 appends commit and YYYY-MM-DD-HH to RELEASE_DESC.
            # These describe the build; -release denotes Rainbond's stable tag.
            current = _key(BUILD_DESCRIPTION.sub("", value.strip()) if isinstance(value, str) else value)
        except ValueError:
            result.update(compatible=False,
                          reason="platform_version_unknown",
                          message="无法识别{}的 Rainbond 版本；此插件要求 Rainbond {} 或更高版本".format(label, minimum))
            return result
        if current < _key(minimum):
            result.update(compatible=False,
                          reason="platform_version_too_low",
                          message="此插件要求 Rainbond {} 或更高版本，{}当前为 {}，请先升级平台".format(minimum, label, value))
            return result
    return result
