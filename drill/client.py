import base64
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from gritquay.codec import digest

BASE = os.environ.get('GRIT_URL', 'http://gateway:8080')


def call(path, value=None, headers=None):
    headers = dict(headers or {})
    data = None
    if value is not None:
        headers['Content-Type'] = 'application/json'
        data = json.dumps(value).encode()
    request = Request(BASE + path, data, headers)
    try:
        result = urlopen(request, timeout=6)
    except HTTPError as error:
        result = error
    with result:
        raw = result.read()
        kind = result.headers.get_content_type()
        return result.code, result.headers, json.loads(raw) if raw and kind == 'application/json' else raw


def bay_call(bay, endpoint, data=None, headers=None, expect=200):
    code, response_headers, value = call(f'/quay/{bay}/{endpoint}', data, headers)
    if code != expect:
        raise RuntimeError(f'{bay}/{endpoint}: expected {expect}, got {code}: {value}')
    return response_headers, value


def part(roll, index, raw, key=None):
    return dict(op='part', roll=roll, slot=index, sha256=digest(raw),
                data=base64.b64encode(raw).decode(), request=key or f'{roll}-p{index}')


def seal(roll, parts, key=None):
    return dict(op='seal', roll=roll, count=len(parts), sha256=digest(b''.join(parts)), request=key or f'{roll}-s')
