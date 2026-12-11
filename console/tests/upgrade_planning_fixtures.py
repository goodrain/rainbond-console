# -*- coding: utf-8 -*-
"""Explicit management observations used by online upgrade regression tests."""

REQUIRED_UPGRADE_COMPONENTS = ("rbd-api", "rbd-worker", "rbd-chaos")


def upgrade_targets(registry="registry.internal"):
    return {"rbd-api": registry + "/rbd-api:v6.13"}


def managed_planning_response(ui_managed=True):
    components = [{
        "name": name,
        "cr_present": True,
        "workload_present": True,
        "ready": True
    } for name in REQUIRED_UPGRADE_COMPONENTS]
    components.append({"name": "rbd-app-ui", "cr_present": ui_managed, "workload_present": ui_managed, "ready": ui_managed})
    return {
        "bean": {
            "target_planning": {
                "protocol_version": 1,
                "namespace": "rbd-system",
                "components": components
            }
        },
        "list": []
    }


def accepted_upgrade_receipt(targets):
    return {
        "bean": {
            "success":
            True,
            "components": [{
                "name": name,
                "target_image": image,
                "status": "Accepted",
                "generation": 3
            } for name, image in targets.items()]
        },
        "list": []
    }
