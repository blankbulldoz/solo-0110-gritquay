from gritquay.codec import digest
from gritquay.faults import Rejection, ReplicaMismatch
from gritquay.intervals import select
from gritquay.parts import part_map
from gritquay.seals import manifest
from gritquay.storage import coherent


def inventory(db, bay, roll):
    coherent(db)
    parts = part_map(db, bay, roll)
    return {'roll': roll, 'parts': parts, 'sealed': manifest(db, bay, roll)}


def read(db, bay, roll, headers):
    coherent(db)
    seal = manifest(db, bay, roll)
    if not seal:
        raise Rejection(404, 'not_published')
    tag = f'"{seal["sha256"]}"'
    response_headers = {'ETag': tag, 'Accept-Ranges': 'bytes'}
    supplied = [part.strip().removeprefix('W/') for part in headers.get('If-None-Match', '').split(',')]
    if tag in supplied or '*' in supplied:
        return 304, response_headers, b''
    requested = headers.get('Range')
    if headers.get('If-Range') not in (None, tag):
        requested = None
    start, stop = select(seal['bytes'], requested)
    parts = part_map(db, bay, roll, include_bytes=True)
    assembled = b''.join(part['content'] for part in parts)
    if len(assembled) != seal['bytes'] or digest(assembled) != seal['sha256']:
        raise ReplicaMismatch('sealed payload does not match published manifest')
    if requested is None:
        return 200, response_headers, assembled
    response_headers['Content-Range'] = f'bytes {start}-{stop - 1}/{seal["bytes"]}'
    return 206, response_headers, assembled[start:stop]
