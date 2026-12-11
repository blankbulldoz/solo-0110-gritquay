import json
from pathlib import Path

from gritquay.codec import encode
from gritquay.faults import Rejection

WEB = Path(__file__).parent / 'web'
MAX_BODY = 92_000


def body(handler):
    try:
        count = int(handler.headers.get('Content-Length', '0'))
    except ValueError:
        raise Rejection(400, 'invalid_length') from None
    if not 1 <= count <= MAX_BODY:
        raise Rejection(413, 'invalid_length')
    try:
        data = json.loads(handler.rfile.read(count))
    except (UnicodeError, ValueError):
        raise Rejection(400, 'invalid_json') from None
    if not isinstance(data, dict):
        raise Rejection(400, 'invalid_json')
    return data


def send(handler, status, payload, mime='application/json; charset=utf-8', headers=None):
    raw = payload if isinstance(payload, bytes) else encode(payload).encode()
    handler.send_response(status)
    handler.send_header('Content-Type', mime)
    if status != 304:
        handler.send_header('Content-Length', str(len(raw)))
    handler.send_header('Cache-Control', 'no-store')
    for key, value in (headers or {}).items():
        handler.send_header(key, str(value))
    handler.end_headers()
    if raw and handler.command != 'HEAD':
        handler.wfile.write(raw)
