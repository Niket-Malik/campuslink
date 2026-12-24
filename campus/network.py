"""Narrow JSON-lines protocol. No shell, arbitrary command, or filesystem RPC."""
import json
import socket


class NetworkError(RuntimeError):
    pass


class Controller:
    def __init__(self, path):
        self.path = path

    def call(self, op, **data):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(8)
                sock.connect(self.path)
                sock.sendall(json.dumps(dict(op=op, **data)).encode() + b'\n')
                with sock.makefile('rb') as stream:
                    reply = json.loads(stream.readline(1024 * 1024))
            if not isinstance(reply, dict):
                raise ValueError('Invalid controller response')
            if not reply.get('ok'):
                raise NetworkError(reply.get('error', 'Controller refused operation'))
            if op == 'snapshot' and (not isinstance(reply.get('epoch'), str) or not isinstance(reply.get('counters'), dict)):
                raise ValueError('Invalid controller snapshot')
            if op == 'binding' and not isinstance(reply.get('mac'), str):
                raise ValueError('Invalid controller binding')
            return reply
        except (OSError, ValueError) as exc:
            raise NetworkError('Gateway controller unavailable') from exc


class OfflineController:
    """Windows UI inspection only. Explicitly refuses network authorization."""
    def call(self, op, **data):
        if op == 'snapshot':
            return {'ok': True, 'epoch': 'offline', 'counters': {}, 'available': False}
        if op == 'reconcile' and not data.get('clients'):
            return {'ok': True}
        raise NetworkError('Linux gateway unavailable; network login cannot be authorized')
