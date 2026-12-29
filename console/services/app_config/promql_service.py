# -*- coding: utf8 -*-
import logging
import os
import platform
import subprocess
from typing import Optional

from console.exception.main import AbortRequest
from goodrain_web.settings import BASE_DIR

logger = logging.getLogger("default")


class PromQLService(object):
    @staticmethod
    def _resolve_promql_parser_path() -> str:
        system = platform.system().lower()
        machine = platform.machine().lower()
        promql_name = "/promql-parser"
        if system == "linux" and machine in ("arm64", "aarch64"):
            promql_name = "/promql-parser-arm64"
        return BASE_DIR + "/bin/" + system + promql_name

    @staticmethod
    def add_or_update_label(component_id: str, promql: str, component_arch: Optional[str] = "") -> str:
        """
        Add service_id label, or replace illegal service_id label
        """
        promql_parser = PromQLService._resolve_promql_parser_path()
        c = subprocess.Popen([os.getenv("PROMQL_PARSER", promql_parser), "--component_id", component_id],
                             stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE,
                             env={'PROMQL': promql})
        new_promql, err = c.communicate()
        if not new_promql:
            logger.warning("ensure service id for promql({}): {}".format(
                promql,
                err))  # type: ignore[str-bytes-safe]  # NOTE: err is bytes from stderr; pre-existing format, no runtime change
            raise AbortRequest("invalid promql", "非法的 prometheus 查询语句")
        return new_promql.decode('UTF-8')


promql_service = PromQLService()
