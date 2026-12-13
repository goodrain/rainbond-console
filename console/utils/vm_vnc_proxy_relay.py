# -*- coding: utf-8 -*-
"""Binary-only VNC relay; callers have already resolved and authorized the VMI."""
from django.http import HttpResponse

ALLOWED_VNC_SUBPROTOCOLS = ('binary', )


def _negotiated_subprotocols(client_ws):
    found = []
    subprotocol = getattr(client_ws, 'subprotocol', None)
    if isinstance(subprotocol, str):
        token = subprotocol.strip().lower()
        if token in ALLOWED_VNC_SUBPROTOCOLS and token not in found:
            found.append(token)
    environ = getattr(client_ws, 'environ', None)
    if isinstance(environ, dict):
        header = environ.get('HTTP_SEC_WEBSOCKET_PROTOCOL', '')
        if isinstance(header, str):
            for part in header.split(','):
                token = part.strip().lower()
                if token in ALLOWED_VNC_SUBPROTOCOLS and token not in found:
                    found.append(token)
    return found


def relay_component_vnc(client_ws, upstream, backend_path):
    import gevent
    from websocket import (ABNF, WebSocketConnectionClosedException, WebSocketException, WebSocketTimeoutException,
                           create_connection)
    try:
        from geventwebsocket import WebSocketError
    except ImportError:
        WebSocketError = ()
    disconnect_errors = (WebSocketConnectionClosedException, WebSocketException, OSError) + (
        (WebSocketError, ) if isinstance(WebSocketError, type) else ())
    backend = None
    jobs = []
    try:
        target = ('wss://' + upstream[8:] if upstream.startswith('https://') else 'ws://' + upstream[7:]) + backend_path
        connect_kwargs = {'timeout': 10}
        subprotocols = _negotiated_subprotocols(client_ws)
        if subprotocols:
            connect_kwargs['subprotocols'] = subprotocols
        backend = create_connection(target, **connect_kwargs)
        backend.settimeout(30)

        def to_backend():
            try:
                while True:
                    data = client_ws.receive()
                    if data is None:
                        return
                    if not isinstance(data, (bytes, bytearray)):
                        return
                    backend.send_binary(bytes(data))
            except disconnect_errors:
                return

        def to_client():
            try:
                while True:
                    try:
                        opcode, data = backend.recv_data()
                    except WebSocketTimeoutException:
                        continue
                    if opcode == ABNF.OPCODE_CLOSE:
                        return
                    if opcode == ABNF.OPCODE_BINARY:
                        client_ws.send(data, binary=True)
                    elif opcode == ABNF.OPCODE_PING:
                        backend.pong(data)
            except disconnect_errors:
                return

        jobs = [gevent.spawn(to_backend), gevent.spawn(to_client)]
        gevent.joinall(jobs, count=1)
    except Exception:
        return HttpResponse('VNC connection unavailable', status=502)
    finally:
        for job in jobs:
            job.kill()
        if backend:
            try:
                backend.close()
            except Exception:
                pass
        try:
            client_ws.close()
        except Exception:
            pass
    return HttpResponse(status=204)
