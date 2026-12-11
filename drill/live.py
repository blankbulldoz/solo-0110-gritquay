import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Event
import time

from drill.client import bay_call, call, part, seal
from drill.evidence import verify_receipts, overlaps, p99
from drill.scenes import await_alignment, new_roll, published, set_pace
from drill.traffic import read_loop, request_record, write_loop
from gritquay.codec import digest


def handover(bay):
    _, before = bay_call(bay, 'board')
    record, value = request_record(bay, 'handover', payload=dict(generation=before['route']['generation'],
                                                               target=before['target']))
    if record['status'] != 200:
        raise RuntimeError(f'handover failed: {value}')
    return record


def reload(bay, **change):
    _, before = bay_call(bay, 'board')
    record, value = request_record(bay, 'pace', payload=dict(revision=before['pace']['revision'], **change))
    if record['status'] != 200:
        raise RuntimeError(f'reload failed: {value}')
    return record


def write(bay, payload, expected=201):
    record, value = request_record(bay, 'intake', payload=payload)
    if record['status'] != expected:
        raise RuntimeError(f'{payload["request"]}: expected {expected}, got {record["status"]}, {value}')
    return record


def read_contrast(bay, roll, expected):
    uri = f'data/{roll}'
    _, full = bay_call(bay, uri)
    _, tail = bay_call(bay, uri, headers={'Range': 'bytes=-19'}, expect=206)
    _, cross = bay_call(bay, uri, headers={'Range': 'bytes=65530-65552'}, expect=206)
    assert full == expected and tail == expected[-19:] and cross == expected[65530:65553]
    return {'full_bytes': len(full), 'cross': digest(cross), 'tail': digest(tail), 'full': digest(full)}


def exercise(workers, delay, size):
    first, sibling = 'ridge', 'shingle'
    tag = new_roll('field')
    initial_process = call('/health')[2]['instance']
    for bay in (first, sibling):
        set_pace(bay)
        await_alignment(bay)
    sibling_before = bay_call(sibling, 'board')[1]['route']
    sealed_roll, slices = published(first, tag, widths=(11, 19, 8))
    assembled = b''.join(slices)
    large_roll, large_parts = published(first, f'{tag}-large', widths=(65536, 65536, 65533, 27))
    large_data = b''.join(large_parts)
    large_before_start = time.monotonic()
    old_bytes = read_contrast(first, large_roll, large_data)
    large_before_ms = (time.monotonic() - large_before_start) * 1000
    draft = f'{tag}-split'
    split = [b'saddle-fan', b'mineral-skim', b'slope-rind']
    recorded = [write(first, part(draft, 2, split[2]))]
    repeated_distinct = part(draft, 2, split[2], f'{tag}-same-content')
    recorded.append(write(first, repeated_distinct))
    boundary = write(first, seal(draft, split), 409)
    assert boundary['value']['missing'] == [0, 1]
    draft_before = bay_call(first, f'roll/{draft}')[1]
    bay_call(first, f'data/{draft}', expect=404)
    starting = await_alignment(first)
    stop, start = Event(), Event()
    with ThreadPoolExecutor(max_workers=workers + 1) as pool:
        traffic = [pool.submit(write_loop, first if i < workers - 2 else sibling, tag, i, delay, size, stop, start)
                   for i in range(workers)]
        reader = pool.submit(read_loop, first, sealed_roll, assembled[7:27], stop, start)
        start.set()
        try:
            time.sleep(.16)
            pause = reload(first, paused=True, batch=24, period_ms=25)
            for index in range(8):
                recorded.append(write(first, part(f'{tag}-debt', index, b'silt' * 128)))
            lag = bay_call(first, 'reconcile')[1]
            refused_status, _, refused = call(f'/quay/{first}/handover',
                                             dict(generation=starting['route']['generation'], target=starting['target']))
            assert refused_status == 409 and refused['error'] == 'relay_paused' and not lag['equal']
            resumed = reload(first, paused=False, batch=24, period_ms=25)
            switch = handover(first)
            assert switch['value']['generation'] == starting['route']['generation'] + 1
            assert bay_call(sibling, 'board')[1]['route'] == sibling_before
            recorded.append(write(first, part(draft, 1, split[1])))
            recorded.append(write(first, part(draft, 0, split[0])))
            recorded.append(write(first, seal(draft, split)))
            after_draft = bay_call(first, f'roll/{draft}')[1]
            large_after_start = time.monotonic()
            new_bytes = read_contrast(first, large_roll, large_data)
            large_after_ms = (time.monotonic() - large_after_start) * 1000
            assert new_bytes == old_bytes
            tunes = []
            # Repeated live updates cover different phases of the writers' request intervals.
            for step in range(12):
                tunes.append(reload(first, paused=False, batch=24 + step % 2 * 4,
                                    period_ms=17 + step % 2 * 8))
                time.sleep(.011 + step % 3 * .004)
            time.sleep(.08)
        finally:
            stop.set()
        client_records = [row for future in traffic for row in future.result()]
        reads = reader.result()
    conflict = write(first, part(draft, 2, b'changed', recorded[0]['request']), 409)
    assert conflict['value']['error'] == 'request_reused'
    replays = [write(first, part(draft, 2, split[2]), 200), write(first, repeated_distinct, 200),
               write(first, seal(draft, split), 200)]
    for item in replays:
        base = next(row for row in recorded if row['request'] == item['request'])
        assert item['value'] == dict(base['value'], duplicate=True)
    audits = {}
    for bay in (first, sibling):
        await_alignment(bay)
        _, snapshot = bay_call(bay, 'reconcile?detail=1')
        audits[bay] = verify_receipts([row for row in client_records + recorded if row['bay'] == bay], snapshot)
    reverse = handover(first)
    assert reverse['value']['site'] == starting['route']['site']
    _, fetched = bay_call(first, f'data/{draft}')
    assert fetched == b''.join(split)
    assert call('/health')[2]['instance'] == initial_process
    first_errors = [row for row in client_records if row['status'] != 201]
    switch_overlap = [row for row in client_records if overlaps(row, switch)]
    reload_overlap = [row for row in client_records if any(overlaps(row, event) for event in (pause, resumed, *tunes))]
    assert not first_errors and switch_overlap and reload_overlap, (len(first_errors), len(switch_overlap), len(reload_overlap))
    assert p99(client_records) <= 600
    assert all(row['status'] == 206 and row['bytes_match'] for row in reads)
    assert {row['route'] for row in reads} == {starting['route']['site'], switch['value']['site']}
    assert all(entry['equal'] and not entry['missing'] and not entry['collisions'] for entry in audits.values())
    return dict(label=tag, workers=workers, write_bytes=size, write_interval_s=delay,
                first_writes=len(client_records), first_errors=len(first_errors), p99_ms=p99(client_records),
                sibling_p99_ms=p99([row for row in client_records if row['bay'] == sibling]),
                crossovers=len(switch_overlap), reload_overlaps=len(reload_overlap), reads=len(reads),
                read_sites=sorted({row['route'] for row in reads}), read_p99_ms=p99(reads),
                switch=switch, reverse=reverse, sibling_unchanged=True, gateway_instance=initial_process,
                before_heads={name: row['head'] for name, row in lag['sites'].items()},
                paused_debt={name: row['pending'] for name, row in lag['sites'].items()},
                draft_before=draft_before, draft_after=after_draft, withheld=boundary['value'],
                repeated_requests=len(replays), intentional_conflict=conflict['value'], verification=audits,
                large_read=dict(same=new_bytes == old_bytes, normal_ms=round(large_before_ms, 3),
                                live_ms=round(large_after_ms, 3), **new_bytes),
                operations=[pause, resumed, switch, *tunes, reverse],
                traffic=client_records, read_traffic=reads, sample_writes=recorded, replays=replays)


def main():
    parser = argparse.ArgumentParser(description='砾舱在线演练')
    parser.add_argument('--workers', type=int, choices=range(4, 13), default=8)
    parser.add_argument('--delay', type=float, default=.055)
    parser.add_argument('--bytes', type=int, choices=range(1, 65537), default=512)
    parser.add_argument('--summary', action='store_true')
    args = parser.parse_args()
    result = exercise(args.workers, args.delay, args.bytes)
    if args.summary:
        for name in ('traffic', 'read_traffic', 'sample_writes', 'replays'):
            result.pop(name)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
