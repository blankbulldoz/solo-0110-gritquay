import json
import sys

from drill.client import bay_call, part, seal
from drill.scenes import await_alignment, new_roll, published, set_pace

BAY = 'ridge'


def archive_probe(kind):
    roll, raw = new_roll('probe'), (b'granite', b'moraine-bed', b'low')
    identity = part(roll, 2, raw[2])
    _, acknowledged = bay_call(BAY, 'intake', identity, expect=201)
    _, repeat = bay_call(BAY, 'intake', identity)
    assert repeat == dict(acknowledged, duplicate=True)
    assert bay_call(BAY, 'intake', part(roll, 2, b'other', identity['request']), expect=409)[1]['error'] == 'request_reused'
    bad_slot = part(roll, 2, b'other', f'{roll}-conflict')
    assert bay_call(BAY, 'intake', bad_slot, expect=409)[1]['error'] == 'part_occupied'
    _, draft = bay_call(BAY, f'roll/{roll}')
    assert [entry['slot'] for entry in draft['parts']] == [2] and not draft['sealed']
    bay_call(BAY, f'data/{roll}', expect=404)
    _, error = bay_call(BAY, 'intake', seal(roll, raw), expect=409)
    assert error['missing'] == [0, 1]
    for index in (1, 0):
        bay_call(BAY, 'intake', part(roll, index, raw[index]), expect=201)
    _, signed = bay_call(BAY, 'intake', seal(roll, raw), expect=201)
    heads, entire = bay_call(BAY, f'data/{roll}')
    assert entire == b''.join(raw)
    ranged, fragment = bay_call(BAY, f'data/{roll}', headers={'Range': 'bytes=4-12'}, expect=206)
    assert fragment == entire[4:13] and ranged['Content-Range'] == f'bytes 4-12/{len(entire)}'
    bay_call(BAY, f'data/{roll}', headers={'If-None-Match': heads['ETag']}, expect=304)
    bay_call(BAY, f'data/{roll}', headers={'Range': 'bytes=100-120'}, expect=416)
    assert bay_call(BAY, f'receipt/{identity["request"]}')[1]['ordinal'] == acknowledged['ordinal']
    return {'check': kind, 'draft_parts': [2], 'missing': error['missing'], 'open_read': 404,
            'published_bytes': len(entire), 'range': ranged['Content-Range'], 'receipt': signed['ordinal']}


def control_probe(kind):
    aligned = await_alignment(BAY)
    start = aligned['route']
    paused = set_pace(BAY, paused=True)
    try:
        roll, _ = published(BAY, 'check-pause')
        _, behind = bay_call(BAY, 'board')
        refused = bay_call(BAY, 'handover', dict(generation=start['generation'], target=behind['target']), expect=409)[1]
        assert refused['error'] == 'relay_paused'
        unequal = bay_call(BAY, 'reconcile')[1]
        assert not unequal['equal']
        stale = bay_call(BAY, 'pace', dict(revision=paused['revision']-1, paused=False, batch=24, period_ms=25), expect=409)[1]
        assert stale['error'] == 'stale_pace'
    finally:
        set_pace(BAY)
    aligned = await_alignment(BAY)
    result = bay_call(BAY, 'handover', dict(generation=start['generation'], target=aligned['target']))[1]
    assert result['generation'] == start['generation'] + 1
    bay_call(BAY, 'handover', dict(generation=start['generation'], target=start['site']), expect=409)
    headers, _ = bay_call(BAY, f'data/{roll}')
    assert headers['X-Grit-Station'] == result['site']
    equal = bay_call(BAY, 'reconcile')[1]
    assert equal['equal']
    records = bay_call(BAY, 'trail')[1]
    while len(records) == 100:
        records = bay_call(BAY, f'trail?after={records[-1]["id"]}')[1]
    assert any(item['kind'] == 'handover' and item['detail']['after']['generation'] == result['generation'] for item in records)
    return {'check': kind, 'declined': refused['error'], 'paused_pending': behind['source']['pending'],
            'resumed': equal['checks'], 'handover': result, 'trail_entries_on_last_page': len(records)}


def main():
    name = sys.argv[1]
    direct = {'intake', 'draft', 'seal', 'read', 'receipt'}
    control = {'relay', 'station-state', 'handover', 'pace', 'reconcile', 'trail'}
    if name in direct:
        result = archive_probe(name)
    elif name in control:
        result = control_probe(name)
    else:
        raise SystemExit(f'unknown workflow: {name}')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
