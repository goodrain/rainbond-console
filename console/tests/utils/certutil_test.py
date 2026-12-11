# coding: utf-8
from unittest import TestCase

import datetime
import ipaddress
import os
import sys
from types import ModuleType

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "src", "openapi-client")))
sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")


def _load_test_dependencies():
    """Keep the existing post-Django-setup import order and module bindings."""
    import django

    django.setup()

    from console.exception.main import ServiceHandleException
    from console.utils.certutil import analyze_cert
    from console.utils.certutil import cert_is_effective
    from console.utils.certutil import parse_subject_alt_names
    from console.utils.certutil import utc2local
    from console.utils.certutil import validate_ca_certificate  # noqa: E402
    return (
        django,
        ServiceHandleException,
        analyze_cert,
        cert_is_effective,
        parse_subject_alt_names,
        utc2local,
        validate_ca_certificate,
    )


(
    django,
    ServiceHandleException,
    analyze_cert,
    cert_is_effective,
    parse_subject_alt_names,
    utc2local,
    validate_ca_certificate,
) = _load_test_dependencies()


class CertUtilTests(TestCase):
    def _generate_cert_and_key(self, expired=False):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "example.com")])
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(
            key.public_key()).serial_number(1).not_valid_before(now - datetime.timedelta(
                days=10)).not_valid_after(now + datetime.timedelta(days=-1 if expired else 365)).add_extension(
                    x509.SubjectAlternativeName([
                        x509.DNSName("example.com"),
                        x509.DNSName("api.example.com"),
                        x509.IPAddress(ipaddress.ip_address("10.0.0.1")),
                    ]),
                    critical=False).sign(key, hashes.SHA256()))
        cert_pem = cert.public_bytes(serialization.Encoding.PEM)
        key_pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        return cert_pem, key_pem

    def _generate_ca_certificate(self, is_ca=True, expired=False):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "client-ca" if is_ca else "client")])
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(
            key.public_key()).serial_number(10 if is_ca else 11).not_valid_before(now - datetime.timedelta(
                days=2)).not_valid_after(now + datetime.timedelta(days=-1 if expired else 365)).add_extension(
                    x509.BasicConstraints(ca=is_ca, path_length=None), critical=True).sign(key, hashes.SHA256()))
        return cert.public_bytes(serialization.Encoding.PEM)

    # capability_id: console.cert.summary
    def test_analyze_cert(self):
        cert_pem, _ = self._generate_cert_and_key()
        info = analyze_cert(cert_pem)
        self.assertIn("example.com", info["issued_to"])
        self.assertIn("api.example.com", info["issued_to"])
        self.assertIn("10.0.0.1", info["issued_to"])
        self.assertFalse(info["has_expired"])

    # capability_id: console.cert.san-parse
    def test_parse_subject_alt_names(self):
        content = "DNS:example.com, DNS:api.example.com, IP Address:10.0.0.1, DNS:127.0.0.1"
        sans = parse_subject_alt_names(content)
        self.assertEqual(sans, ["example.com", "api.example.com", "10.0.0.1"])

    # capability_id: console.cert.utc-to-local
    def test_utc2local(self):
        local_time = utc2local("20260329093000Z")
        self.assertIn("2026-03-29", local_time)

    # capability_id: console.cert.key-match
    def test_cert_is_effective(self):
        cert_pem, key_pem = self._generate_cert_and_key()
        self.assertTrue(cert_is_effective(cert_pem, key_pem))

        wrong_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        wrong_key_pem = wrong_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                serialization.NoEncryption())
        with self.assertRaises(ServiceHandleException):
            cert_is_effective(cert_pem, wrong_key_pem)

    # capability_id: console.cert.key-format-compatibility
    def test_cert_is_effective_matches_equivalent_private_key_encodings(self):
        cert_pem, key_pem = self._generate_cert_and_key()
        key = serialization.load_pem_private_key(key_pem, password=None)
        for encoding in (serialization.PrivateFormat.PKCS8, serialization.PrivateFormat.TraditionalOpenSSL):
            encoded = key.private_bytes(serialization.Encoding.PEM, encoding, serialization.NoEncryption())
            self.assertTrue(cert_is_effective(cert_pem, encoded))
            self.assertTrue(cert_is_effective(cert_pem, encoded.decode("ascii")))

    # capability_id: console.cert.key-format-compatibility
    def test_cert_is_effective_rejects_a_public_key_without_private_material(self):
        cert_pem, key_pem = self._generate_cert_and_key()
        key = serialization.load_pem_private_key(key_pem, password=None)
        public_pem = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        with self.assertRaises(ServiceHandleException):
            cert_is_effective(cert_pem, public_pem)

    # capability_id: console.cert.expired-reject
    def test_cert_is_effective_rejects_expired_cert(self):
        cert_pem, key_pem = self._generate_cert_and_key(expired=True)
        with self.assertRaises(ServiceHandleException):
            cert_is_effective(cert_pem, key_pem)

    # capability_id: console.cert.invalid-private-key
    def test_cert_is_effective_rejects_invalid_private_key(self):
        cert_pem, _ = self._generate_cert_and_key()
        with self.assertRaises(ServiceHandleException):
            cert_is_effective(cert_pem, b"not-a-private-key")

    # capability_id: console.gateway.client-ca-management
    def test_validate_ca_certificate(self):
        self.assertTrue(validate_ca_certificate(self._generate_ca_certificate()))

        with self.assertRaises(ServiceHandleException):
            validate_ca_certificate(self._generate_ca_certificate(is_ca=False))
        with self.assertRaises(ServiceHandleException):
            validate_ca_certificate(self._generate_ca_certificate(expired=True))
        with self.assertRaises(ServiceHandleException):
            validate_ca_certificate(b"not-a-certificate")
