# -*- coding: utf-8 -*-
"""Scoped VNC URL validation; upstreams are administrator-configured per region."""
import json
import os
import re
from urllib.parse import quote, unquote, urlencode, urlparse

from django.core.exceptions import ImproperlyConfigured
from django.http import Http404


def get_vm_vnc_upstream(region_name):
    try:
        upstreams = json.loads(os.environ.get('RAINBOND_VM_VNC_PROXY_UPSTREAMS', '{}'))
    except (TypeError, ValueError):
        raise ImproperlyConfigured('VM VNC proxy region map is invalid')
    if not isinstance(upstreams, dict):
        raise ImproperlyConfigured('VM VNC proxy region map is invalid')
    upstream = upstreams.get(region_name, '')
    if not upstream:
        return ''
    if not isinstance(upstream, str):
        raise ImproperlyConfigured('VM VNC proxy upstream must be a string')
    parsed = urlparse(upstream)
    if (parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password
            or parsed.path not in ('', '/') or parsed.query or parsed.fragment):
        raise ImproperlyConfigured('VM VNC proxy upstream must be an HTTP origin without credentials')
    return upstream.rstrip('/')


def component_vnc_prefix(tenant, service):
    values = (service.service_region, tenant.tenant_name, service.service_alias)
    return '/console/regions/{}/teams/{}/apps/{}/vnc/'.format(*(quote(str(value), safe='') for value in values))


def request_external_origin(request):
    fallback = urlparse(request.build_absolute_uri('/'))
    meta = getattr(request, 'META', {}) or {}
    forwarded_proto = meta.get('HTTP_X_FORWARDED_PROTO', '')
    scheme = forwarded_proto.split(',', 1)[0].strip().lower() if isinstance(forwarded_proto, str) and forwarded_proto else ''
    if scheme not in ('http', 'https'):
        scheme = fallback.scheme
    forwarded_host = meta.get('HTTP_X_FORWARDED_HOST', '')
    host = forwarded_host.split(',', 1)[0].strip() if isinstance(forwarded_host, str) and forwarded_host else ''
    if host:
        parsed_host = urlparse('{}://{}'.format(scheme, host))
        try:
            _ = parsed_host.port
        except ValueError:
            host = ''
        if (not parsed_host.hostname or parsed_host.username or parsed_host.password or parsed_host.path or parsed_host.query
                or parsed_host.fragment):
            host = ''
    return scheme, host or fallback.netloc


def normalize_origin(scheme, netloc):
    normalized_scheme = (scheme or '').lower()
    if normalized_scheme not in ('http', 'https') or not netloc:
        return normalized_scheme, (netloc or '').lower()
    parsed = urlparse('{}://{}'.format(normalized_scheme, netloc))
    host = (parsed.hostname or '').lower()
    if not host:
        return normalized_scheme, netloc.lower()
    if ':' in host:
        host = '[{}]'.format(host)
    try:
        port = parsed.port
    except ValueError:
        return normalized_scheme, netloc.lower()
    if port is None or (normalized_scheme == 'http' and port == 80) or (normalized_scheme == 'https' and port == 443):
        return normalized_scheme, host
    return normalized_scheme, '{}:{}'.format(host, port)


def build_component_vnc_url(request, tenant, service):
    if service.extend_method != 'vm' or not get_vm_vnc_upstream(service.service_region):
        return ''
    prefix = component_vnc_prefix(tenant, service)
    scheme, netloc = request_external_origin(request)
    base = '{}://{}{}'.format(scheme, netloc, prefix + 'vnc_lite.html')
    # noVNC uses an origin-relative WS path; never expose credentials in the URL.
    return base + '?' + urlencode({'path': prefix.lstrip('/') + 'websockify'})


def validate_static_path(path):
    decoded = unquote(path)
    if decoded != path or '\\' in path or '%' in path or any(piece in ('', '.', '..') for piece in path.split('/')):
        raise Http404()
    if path == 'vnc_lite.html':
        return path
    if not re.fullmatch(r'(?:app|core|vendor)/[A-Za-z0-9_./-]+\.(?:js|css|png|svg|ico|woff2?|ttf|map)', path):
        raise Http404()
    return path


def component_vnc_backend_path(tenant, service, app):
    namespace = str(tenant.namespace)
    name = '{}-{}'.format(app.k8s_app, service.k8s_component_name)
    if not re.fullmatch(r'[a-z0-9][a-z0-9.-]*', namespace) or not re.fullmatch(r'[a-z0-9][a-z0-9.-]*', name):
        raise Http404()
    return '/k8s/apis/subresources.kubevirt.io/v1alpha3/namespaces/{}/virtualmachineinstances/{}/vnc'.format(namespace, name)
