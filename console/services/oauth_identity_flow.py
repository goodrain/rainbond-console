# -*- coding: utf-8 -*-
"""Database-backed, browser-bound authorization transactions for identity providers."""
import hashlib
import hmac
import secrets
from datetime import timedelta
from urllib.parse import urlsplit

from django.core import signing
from django.db import transaction
from django.utils import timezone

from console.models.main import OAuthIdentityFlow
from console.exception.main import ServiceHandleException
from console.services.oauth_identity_accounts import (
    IdentityError,
    active_identity_user,
    identity_service,
    resolve_identity_account,
)
from console.services.oauth_identity_config import ProviderProfile, identity_service_fingerprint, validate_identity_callback
from console.utils.oauth.oauth_types import get_oauth_instance

BROWSER_COOKIE = "__Host-rbd_identity_browser"
RESULT_COOKIE = "__Host-rbd_identity_result"
COOKIE_PATH = "/"
BROWSER_SALT = "console.oauth.identity-browser"
RESULT_SALT = "console.oauth.identity-result"
BROWSER_TTL = 86400
PENDING_TTL = 600
RESULT_TTL = 60


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _cookie(request, name, salt, max_age):
    value = request.COOKIES.get(name, "")
    if not isinstance(value, str) or len(value) > 1024:
        raise IdentityError("invalid_flow")
    try:
        return signing.loads(value, salt=salt, max_age=max_age)
    except signing.BadSignature:
        raise IdentityError("invalid_flow")


def browser_nonce(request):
    nonce = _cookie(request, BROWSER_COOKIE, BROWSER_SALT, BROWSER_TTL)
    if not isinstance(nonce, str) or not 32 <= len(nonce) <= 128:
        raise IdentityError("invalid_flow")
    return nonce


def require_same_origin(request, service):
    """Trust only the configured callback origin, never arbitrary Host/forwarded headers."""
    callback = urlsplit(validate_identity_callback(service.redirect_uri))
    expected = (callback.scheme, callback.netloc)
    origin = request.META.get("HTTP_ORIGIN")
    referer = request.META.get("HTTP_REFERER")
    candidate = origin if origin is not None else referer
    if not isinstance(candidate, str) or not candidate or len(candidate) > 4096:
        raise IdentityError("invalid_flow")
    try:
        actual = urlsplit(candidate)
        if (actual.username is not None or actual.password is not None or (actual.scheme, actual.netloc) != expected
                or actual.fragment or (origin is not None and (actual.path or actual.query))):
            raise IdentityError("invalid_flow")
    except ValueError:
        raise IdentityError("invalid_flow")


def _check_config(flow, service):
    if not hmac.compare_digest(flow.config_hash, identity_service_fingerprint(service)):
        raise IdentityError("invalid_flow")


def start_identity(request, service_id, purpose="login"):
    service = identity_service(service_id)
    user_id = None
    if purpose == "bind":
        require_same_origin(request, service)
        user = getattr(request, "user", None)
        user_id = getattr(user, "pk", None)
        if user_id is None:
            raise IdentityError("identity_unavailable")
        active_identity_user(user_id, service.eid)
    elif purpose != "login":
        raise IdentityError("invalid_flow")
    try:
        nonce = browser_nonce(request)
        cookie = request.COOKIES[BROWSER_COOKIE]
    except IdentityError:
        nonce = secrets.token_urlsafe(32)
        cookie = signing.dumps(nonce, salt=BROWSER_SALT)
    now = timezone.now()
    # Indexed, bounded cleanup works across workers without a background process.
    expired = list(OAuthIdentityFlow.objects.filter(expires_at__lt=now).values_list("pk", flat=True)[:100])
    OAuthIdentityFlow.objects.filter(pk__in=expired).delete()
    state = secrets.token_urlsafe(32)
    flow = OAuthIdentityFlow.objects.create(state_hash=_digest(state),
                                            browser_hash=_digest(nonce),
                                            service_id=service.pk,
                                            config_hash=identity_service_fingerprint(service),
                                            purpose=purpose,
                                            user_id=user_id,
                                            verifier=secrets.token_urlsafe(48),
                                            nonce=secrets.token_urlsafe(32),
                                            expires_at=now + timedelta(seconds=PENDING_TTL))
    try:
        adapter = get_oauth_instance(service.oauth_type, oauth_service=service)
        authorize_url = adapter.authorize_url(flow, state)
        parsed = urlsplit(authorize_url)
        if parsed.scheme != "https" or not parsed.netloc or parsed.username is not None or parsed.password is not None:
            raise IdentityError("authentication_failed")
    except Exception:
        OAuthIdentityFlow.objects.filter(pk=flow.pk).update(status="consumed", verifier="", nonce="")
        raise IdentityError("authentication_failed")
    return authorize_url, cookie


def callback_identity(request):
    """Claim state once before network work; normalized identity is the only saved result."""
    state = request.GET.get("state")
    if not isinstance(state, str) or not 32 <= len(state) <= 128:
        raise IdentityError("invalid_flow")
    nonce = browser_nonce(request)
    now = timezone.now()
    flow = OAuthIdentityFlow.objects.filter(state_hash=_digest(state),
                                            browser_hash=_digest(nonce),
                                            status="pending",
                                            expires_at__gt=now).first()
    if flow is None:
        raise IdentityError("invalid_flow")
    claimed = OAuthIdentityFlow.objects.filter(pk=flow.pk, status="pending", expires_at__gt=now).update(status="processing")
    if claimed != 1:
        raise IdentityError("invalid_flow")
    profile, error = {}, ""
    try:
        service = identity_service(flow.service_id)
        _check_config(flow, service)
        code = request.GET.get("code")
        if request.GET.get("error") or not isinstance(code, str) or not code or len(code) > 4096:
            raise IdentityError("authentication_failed")
        adapter = get_oauth_instance(service.oauth_type, oauth_service=service)
        identity = adapter.exchange_identity(code, flow)
        if not isinstance(identity, ProviderProfile):
            raise IdentityError("authentication_failed")
        if service.oauth_type == "feishu" and identity.tenant_key != service.provider_config.get("tenant_key"):
            raise IdentityError("authentication_failed")
        profile = identity.as_dict()
        # Configuration may have changed while the external HTTP request was in progress.
        _check_config(flow, identity_service(flow.service_id))
    except IdentityError as exc:
        error = exc.code
    except Exception:
        error = "authentication_failed"
    saved = OAuthIdentityFlow.objects.filter(pk=flow.pk, status="processing", expires_at__gt=timezone.now()).update(
        profile=profile if not error else {},
        error_code=error,
        status="ready",
        verifier="",
        nonce="",
        expires_at=timezone.now() + timedelta(seconds=RESULT_TTL))
    if saved != 1:
        raise IdentityError("invalid_flow")
    return signing.dumps(flow.pk, salt=RESULT_SALT)


def complete_identity(request):
    """Consume the browser-bound result and mutate accounts atomically, once."""
    result_id = _cookie(request, RESULT_COOKIE, RESULT_SALT, RESULT_TTL)
    if not isinstance(result_id, int) or isinstance(result_id, bool):
        raise IdentityError("invalid_flow")
    nonce = browser_nonce(request)
    error, result = None, None
    with transaction.atomic():
        flow = OAuthIdentityFlow.objects.select_for_update().filter(pk=result_id,
                                                                    browser_hash=_digest(nonce),
                                                                    status="ready",
                                                                    expires_at__gt=timezone.now()).first()
        if flow is None:
            raise IdentityError("invalid_flow")
        # Even error-result consumption needs a validated origin. Get a stored callback
        # when disabled, so a changed policy can still be consumed safely and reported.
        from console.models.main import OAuthServices
        stored_service = OAuthServices.objects.filter(pk=flow.service_id).first()
        if stored_service is None:
            raise IdentityError("identity_unavailable")
        require_same_origin(request, stored_service)
        try:
            service = identity_service(flow.service_id, lock=True)
            _check_config(flow, service)
            if flow.error_code:
                raise IdentityError(flow.error_code)
            if flow.purpose == "bind":
                if getattr(getattr(request, "user", None), "pk", None) != flow.user_id or flow.user_id is None:
                    raise IdentityError("identity_unavailable")
                active_identity_user(flow.user_id, service.eid)
            identity = ProviderProfile(**flow.profile)
            user = resolve_identity_account(service, identity, flow.purpose, flow.user_id)
            result = (flow.purpose, user)
        except IdentityError as exc:
            error = exc
        except (TypeError, ValueError, ServiceHandleException):
            error = IdentityError("authentication_failed")
        flow.status, flow.profile, flow.verifier, flow.nonce = "consumed", {}, "", ""
        flow.error_code = ""
        flow.save(update_fields=("status", "profile", "verifier", "nonce", "error_code"))
    # Raise outside atomic: failures must still consume the result, not roll back that state.
    if error:
        raise error
    return result
