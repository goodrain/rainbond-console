# -*- coding: utf-8 -*-
# creater by: barnett
import datetime
import logging
import time

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.x509.oid import NameOID

from console.utils.exception import (ServiceHandleException, err_cert_expired, err_cert_mismatch, err_invalid_cert,
                                     err_invalid_private_key, err_cert_not_ca)

logger = logging.getLogger("default")


def _load_certificate(content):
    content = content.encode("utf-8") if isinstance(content, str) else content
    return x509.load_pem_x509_certificate(content)


def _common_name(name):
    values = name.get_attributes_for_oid(NameOID.COMMON_NAME)
    return values[0].value if values else None


def _has_expired(cert):
    return cert.not_valid_after_utc < datetime.datetime.now(datetime.timezone.utc)


def analyze_cert(content):
    data = {}
    cert = _load_certificate(content)
    common_name = _common_name(cert.subject)
    sans = []
    try:
        names = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        names = []
    labels = []
    for name in names:
        if isinstance(name, x509.DNSName):
            labels.append("DNS:" + name.value)
        elif isinstance(name, x509.IPAddress):
            labels.append("IP Address:" + str(name.value))
        else:
            labels.append("other:")
    if labels:
        sans = parse_subject_alt_names(", ".join(labels))
    if common_name not in sans:
        sans.append(common_name)
    issued_by = _common_name(cert.issuer)
    data["issued_to"] = sans
    data["has_expired"] = _has_expired(cert)
    data["issued_by"] = "Let's Encrypt签发" if issued_by == "rainbond" else "第三方签发"
    data["end_data"] = utc2local(cert.not_valid_after_utc.strftime("%Y%m%d%H%M%SZ"))
    return data


def parse_subject_alt_names(content):
    subject_alt_names = []
    if ',' in content:
        kvs = content.split(',')
        for kv in kvs:
            if ':' in kv:
                k, v = kv.split(':')
                k = k.strip().replace('\'', '')
                if k == 'DNS' or k == 'IP Address':
                    if len(v.strip()) > 0 and v.strip() != '127.0.0.1':
                        subject_alt_names.append(v.strip())
    return subject_alt_names


def cert_is_effective(content, private_key):
    """分析证书是否有效"""
    try:
        cert = _load_certificate(content)
        has_expired = _has_expired(cert)  # 是否过期
        if has_expired:
            raise err_cert_expired
    except ServiceHandleException:
        raise err_cert_expired
    except Exception as e:
        logger.warning("loading certificate: {}".format(e))
        raise err_invalid_cert
    """Determine whether the private key format is correct and whether the key pairs match"""
    try:
        key_bytes = private_key.encode("utf-8") if isinstance(private_key, str) else private_key
        pri_key = serialization.load_pem_private_key(key_bytes, password=None)
    except Exception:
        raise err_invalid_private_key
    try:
        private_public = pri_key.public_key().public_bytes(serialization.Encoding.DER,
                                                           serialization.PublicFormat.SubjectPublicKeyInfo)
        certificate_public = cert.public_key().public_bytes(serialization.Encoding.DER,
                                                            serialization.PublicFormat.SubjectPublicKeyInfo)
        if private_public != certificate_public:
            raise err_cert_mismatch
    except Exception:
        raise err_cert_mismatch
    return True


def validate_ca_certificate(content):
    """Validate a PEM certificate used as a gateway client trust anchor."""
    try:
        cert = _load_certificate(content)
    except Exception as e:
        logger.warning("loading CA certificate: {}".format(e))
        raise err_invalid_cert
    if _has_expired(cert):
        raise err_cert_expired

    try:
        is_ca = cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
    except x509.ExtensionNotFound:
        is_ca = False
    if not is_ca:
        raise err_cert_not_ca
    return True


def utc2local(utc_st):
    '''UTC时间转本地时间（+8:00）'''
    utc_format = "%Y%m%d%H%M%SZ"
    utc_st = datetime.datetime.strptime(utc_st, utc_format)
    now_stamp = time.time()
    local_time = datetime.datetime.fromtimestamp(now_stamp)
    utc_time = datetime.datetime.utcfromtimestamp(now_stamp)
    offset = local_time - utc_time
    local_st = utc_st + offset
    return str(local_st)
