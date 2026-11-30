"""Internal cleanup bridge: no browser identity or arbitrary upstream headers."""
import os
from typing import Any

from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from console.services.cleanup_core_bridge import decode_core_request, verify_core_request
from console.services.cleanup_gateway import CleanupGatewayUnavailable
from console.services.cleanup_installation import resolve_gateway_key
from console.services.cleanup_system_coordination import resolve_system_coordination_key
from www.apiclient.regionapi import RegionInvokeApi


class CleanupCoreBridgeView(APIView):
    @staticmethod
    def resolve_key(enterprise_id: str, region_name: str) -> bytes:
        return resolve_gateway_key(enterprise_id, region_name)
    authentication_classes = []
    permission_classes = [AllowAny]
    http_method_names = ['post']

    def finalize_response(self, request: Request, response: Response, *args: Any, **kwargs: Any) -> Response:
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Cache-Control'] = 'no-store'
        return response

    def post(self, request: Request, enterprise_id: str, region_name: str) -> Response:
        enterprise = os.environ.get('CLEANUP_SOURCE_ENTERPRISE_ID', '')
        regions = os.environ.get('CLEANUP_SOURCE_REGIONS', '')
        if (enterprise and enterprise != enterprise_id) or (regions and region_name not in regions.split(',')):
            return Response({'msg': 'FORBIDDEN'}, status=403)
        length = request.META.get('CONTENT_LENGTH', '')
        if length and (not str(length).isdigit() or len(str(length)) > 10 or int(length) > 65536):
            return Response({'msg': 'INVALID_COORDINATION_REQUEST'}, status=400)
        raw = request.body
        try:
            path, body = decode_core_request(raw)
        except ValueError:
            return Response({'msg': 'INVALID_COORDINATION_REQUEST'}, status=400)
        try:
            key = self.resolve_key(enterprise_id, region_name)
        except CleanupGatewayUnavailable:
            verifier = getattr(self, 'verify_in_region', None)
            if verifier is None:
                from console.services.cleanup_core_bridge import verify_base_plugin_request
                try:
                    verified = verify_base_plugin_request(
                        request.get_full_path(), enterprise_id, region_name,
                        request.headers.get('X-Cleanup-Coordination-Time', ''),
                        request.headers.get('X-Cleanup-Coordination-Signature', ''), raw)
                except CleanupGatewayUnavailable:
                    return Response({'msg': 'COORDINATION_UNAVAILABLE'}, status=503)
            elif os.environ.get('CLEANUP_SYSTEM_COORDINATION_FILE'):
                return Response({'msg': 'COORDINATION_UNAVAILABLE'}, status=503)
            else:
                try:
                    verified = verifier(request, enterprise_id, region_name, raw)
                except CleanupGatewayUnavailable:
                    return Response({'msg': 'COORDINATION_UNAVAILABLE'}, status=503)
        else:
            verified = verify_core_request(request.get_full_path(), enterprise_id, region_name,
                                           request.headers.get('X-Cleanup-Coordination-Time', ''),
                                           request.headers.get('X-Cleanup-Coordination-Signature', ''), raw, key)
            if not verified and getattr(self, 'verify_in_region', None) is None:
                from console.services.cleanup_core_bridge import verify_base_plugin_request
                try:
                    verified = verify_base_plugin_request(
                        request.get_full_path(), enterprise_id, region_name,
                        request.headers.get('X-Cleanup-Coordination-Time', ''),
                        request.headers.get('X-Cleanup-Coordination-Signature', ''), raw)
                except CleanupGatewayUnavailable:
                    verified = False
        if not verified:
            return Response({'msg': 'FORBIDDEN'}, status=403)
        try:
            api = RegionInvokeApi()
            from console.services.cleanup_writer_registration import announce_console_writer
            announce_console_writer(enterprise_id, region_name, api)
            status, result = api.cleanup_proxy_request(enterprise_id, region_name, path, body)
        except Exception:
            return Response({'msg': 'COORDINATION_UNAVAILABLE'}, status=503)
        return Response(result, status=status)


class CleanupSystemCoreBridgeView(CleanupCoreBridgeView):
    """Separate URL and trust root for platform services surviving plugin removal."""

    @staticmethod
    def resolve_key(enterprise_id: str, region_name: str) -> bytes:
        return resolve_system_coordination_key(enterprise_id, region_name)

    def verify_in_region(self, request: Request, enterprise_id: str, region_name: str, raw: bytes) -> bool:
        from console.services.cleanup_system_coordination import verify_system_coordination_request
        return verify_system_coordination_request(request.get_full_path(), enterprise_id, region_name,
                                                  request.headers.get('X-Cleanup-Coordination-Time', ''),
                                                  request.headers.get('X-Cleanup-Coordination-Signature', ''), raw)
