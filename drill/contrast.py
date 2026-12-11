"""Repeatable field inputs for comparing draft, seal and receipt decisions."""
import json
import time

from drill.client import bay_call, part, seal
from drill.scenes import await_alignment, new_roll, set_pace
from gritquay.codec import digest


def timed(bay, endpoint, value=None, *, status=200, headers=None):
    started = time.monotonic()
    response, result = bay_call(bay, endpoint, value, headers=headers, expect=status)
    return round((time.monotonic() - started) * 1000, 3), response, result


def run():
    ridge, shingle = 'ridge', 'shingle'
    roll = new_roll('comparison')
    good = (b'firn-band', b'clast-fan', b'dry-cap')
    wrong = b'fine-sand'
    for bay in (ridge, shingle):
        set_pace(bay)
        await_alignment(bay)
    set_pace(ridge, paused=True)
    observed = {}
    try:
        timed(ridge, 'intake', part(roll, 2, good[2]), status=201)
        _, _, result = timed(ridge, 'intake', seal(roll, good), status=409)
        assert result['missing'] == [0, 1]
        observed['missing'] = result['missing']
        timed(ridge, 'intake', part(roll, 0, good[0]), status=201)
        timed(ridge, 'intake', part(roll, 1, wrong), status=201)
        ms, _, result = timed(ridge, 'intake', seal(roll, good), status=422)
        assert result['error'] == 'bad_roll_digest'
        observed['wrong_same_length'] = dict(ms=ms, actual=digest(wrong), expected=digest(good[1]),
                                             slot=1, length=len(wrong), error=result['error'])
        observed['draft_only'] = timed(ridge, f'roll/{roll}')[2]
        observed['wait_for_publish'] = timed(ridge, f'data/{roll}', status=404)[2]
        first = timed(shingle, 'intake', part(roll, 1, good[1]), status=201)[2]
        matching = timed(shingle, 'intake', part(roll, 1, good[1], f'{roll}-again'), status=201)[2]
        assert first['result']['new_part'] and not matching['result']['new_part']
        observed['same_part_two_receipts'] = [first, matching]
        for index in (0, 2):
            timed(shingle, 'intake', part(roll, index, good[index]), status=201)
        ms, _, sealed = timed(shingle, 'intake', seal(roll, good), status=201)
        observed['successful_seal'] = dict(ms=ms, result=sealed)
        ms, h, data = timed(shingle, f'data/{roll}', status=206, headers={'Range': 'bytes=7-12'})
        assert data == b''.join(good)[7:13]
        observed['sealed_range'] = dict(ms=ms, tag=h['ETag'], content_range=h['Content-Range'], body=data.hex())
        _, _, ahead = timed(ridge, 'reconcile')
        assert not ahead['equal']
        matched = await_alignment(shingle)
        observed['noninterference'] = dict(ridge_debt=sum(site['pending'] for site in ahead['sites'].values()),
                                           shingle_watermark=matched['candidate']['head'])
    finally:
        set_pace(ridge)
    caught = await_alignment(ridge)
    observed['healed'] = caught['source']
    return observed


if __name__ == '__main__':
    print(json.dumps(run(), ensure_ascii=False))
