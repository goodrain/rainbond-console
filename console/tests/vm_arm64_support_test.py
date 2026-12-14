import collections
import os
import secrets
from types import ModuleType
from unittest import TestCase

for attr in ("Mapping", "MutableMapping", "Sequence", "Iterable", "Iterator"):
    if not hasattr(collections, attr):
        setattr(collections, attr, getattr(collections.abc, attr))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")

import sys  # noqa: E402

sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))
if "openapi_client" not in sys.modules:
    openapi_client_module = ModuleType("openapi_client")
    configuration_module = ModuleType("openapi_client.configuration")
    rest_module = ModuleType("openapi_client.rest")

    class _DummyConfiguration(object):
        def __init__(self):
            self.client_side_validation = False
            self.host = ""
            self.api_key = {}

    class _DummyApiException(Exception):
        status = 500
        body = ""

    openapi_client_module.ApiClient = object
    openapi_client_module.MarketOpenapiApi = object
    configuration_module.Configuration = _DummyConfiguration
    rest_module.ApiException = _DummyApiException
    sys.modules["openapi_client"] = openapi_client_module
    sys.modules["openapi_client.configuration"] = configuration_module
    sys.modules["openapi_client.rest"] = rest_module

import django  # noqa: E402

django.setup()

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat  # noqa: E402

from console.services.virtual_machine import (  # noqa: E402
    VM_UBUNTU_NOBLE_ARM64_QCOW2_URL,
    VM_UBUNTU_NOBLE_QCOW2_URL,
    vms,
)
from console.views.app_create.vm_run import (  # noqa: E402
    PUBLIC_VM_IMAGE_NAMES,
    resolve_public_vm_image,
)


def _synthetic_public_key():
    key = Ed25519PrivateKey.generate().public_key()
    return key.public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode("ascii")


def _runtime_password(length=24):
    return (secrets.token_urlsafe(length) + "Aa1!")[:length]


class VMARM64SupportTests(TestCase):
    def test_arm64_ubuntu_noble_example_accepts_ssh_key_login(self):
        result = vms.prepare_vm_login_bootstrap(
            login_method="ssh_key",
            ssh_username="ubuntu",
            ssh_public_key=_synthetic_public_key(),
            source_type="url",
            vm_url=VM_UBUNTU_NOBLE_ARM64_QCOW2_URL,
            image_format="qcow2",
            arch="arm64",
            boot_mode="uefi",
            os_name="Ubuntu 24.04",
            os_family="linux",
        )
        self.assertIsNotNone(result)
        self.assertEqual(result["login_method"], "ssh_key")
        self.assertEqual(result["ssh_username"], "ubuntu")

    def test_arm64_ubuntu_noble_example_accepts_password_login(self):
        result = vms.prepare_vm_login_bootstrap(
            login_method="password",
            ssh_username="ubuntu",
            login_password=_runtime_password(),
            source_type="url",
            vm_url=VM_UBUNTU_NOBLE_ARM64_QCOW2_URL,
            image_format="qcow2",
            arch="arm64",
            boot_mode="uefi",
            os_name="Ubuntu 24.04",
            os_family="linux",
            password_bootstrap_supported=True,
        )
        self.assertIsNotNone(result)
        self.assertEqual(result["login_method"], "password")
        self.assertEqual(result["ssh_username"], "ubuntu")
        self.assertTrue(result["login_password_hash"].startswith("$6$"))

    def test_mismatched_arch_and_ubuntu_noble_url_is_rejected_for_password_login(self):
        with self.assertRaises(ValueError):
            vms.prepare_vm_login_bootstrap(
                login_method="password",
                ssh_username="ubuntu",
                login_password=_runtime_password(),
                source_type="url",
                vm_url=VM_UBUNTU_NOBLE_QCOW2_URL,
                image_format="qcow2",
                arch="arm64",
                boot_mode="uefi",
                os_name="Ubuntu 24.04",
                os_family="linux",
                password_bootstrap_supported=True,
            )

        with self.assertRaises(ValueError):
            vms.prepare_vm_login_bootstrap(
                login_method="password",
                ssh_username="ubuntu",
                login_password=_runtime_password(),
                source_type="url",
                vm_url=VM_UBUNTU_NOBLE_ARM64_QCOW2_URL,
                image_format="qcow2",
                arch="amd64",
                boot_mode="uefi",
                os_name="Ubuntu 24.04",
                os_family="linux",
                password_bootstrap_supported=True,
            )

    def test_public_vm_images_resolve_by_arch(self):
        arm_ubuntu = resolve_public_vm_image("ubuntu-22.04.5-lts-arm64", "arm64")
        self.assertIsNotNone(arm_ubuntu)
        self.assertIn("arm64", arm_ubuntu["url"])
        self.assertIn("ubuntu-22.04.5-lts-arm64", PUBLIC_VM_IMAGE_NAMES)

        arm_debian = resolve_public_vm_image("debian-13.8.0-arm64", "arm64")
        self.assertIsNotNone(arm_debian)
        self.assertIn("arm64", arm_debian["url"])

        arm_centos = resolve_public_vm_image("centos-stream-9-dvd1-arm64", "arm64")
        self.assertIsNotNone(arm_centos)
        self.assertIn("aarch64", arm_centos["url"])

        amd_ubuntu = resolve_public_vm_image("ubuntu-22.04.5-lts", "amd64")
        self.assertIsNotNone(amd_ubuntu)
        self.assertIn("amd64", amd_ubuntu["url"])
