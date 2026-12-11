import base64
import binascii
import re

from gritquay.codec import digest
from gritquay.config import MAX_PART_BYTES, MAX_PARTS
from gritquay.faults import Rejection


TOKEN = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,71}\Z')
HEX = re.compile(r'[0-9a-f]{64}\Z')


def token(value, name):
    if not isinstance(value, str) or not TOKEN.fullmatch(value):
        raise Rejection(400, 'invalid_field', field=name)
    return value


def number(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise Rejection(400, 'invalid_field', field=name)
    return value


def checksum(value):
    if not isinstance(value, str) or not HEX.fullmatch(value):
        raise Rejection(400, 'invalid_field', field='sha256')
    return value


def request(body):
    identity = token(body.get('request'), 'request')
    operation = body.get('op')
    roll = token(body.get('roll'), 'roll')
    sha = checksum(body.get('sha256'))
    if operation == 'part':
        slot = number(body.get('slot'), 'slot', 0, MAX_PARTS - 1)
        try:
            data = base64.b64decode(body.get('data', ''), validate=True)
        except (TypeError, ValueError, binascii.Error):
            raise Rejection(400, 'invalid_field', field='data') from None
        number(len(data), 'length', 1, MAX_PART_BYTES)
        if sha != digest(data):
            raise Rejection(422, 'bad_part_digest')
        return identity, dict(op=operation, roll=roll, sha256=sha, slot=slot,
                              data=base64.b64encode(data).decode('ascii'))
    if operation == 'seal':
        count = number(body.get('count'), 'count', 1, MAX_PARTS)
        return identity, dict(op=operation, roll=roll, sha256=sha, count=count)
    raise Rejection(400, 'invalid_field', field='op')
