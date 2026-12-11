import time

from drill.client import call, part


def request_record(bay, action, *, payload=None, headers=None):
    start = time.time_ns()
    code, response_headers, body = call(f'/quay/{bay}/{action}', payload, headers)
    return dict(bay=bay, action=action, begin_ns=start, end_ns=time.time_ns(), status=code,
                request=payload.get('request') if payload else None,
                route=response_headers.get('X-Grit-Station'),
                value=body if isinstance(body, (dict, list)) else None), body


def write_loop(bay, prefix, index, delay, size, stop, start):
    records = []
    start.wait()
    sequence = 0
    while not stop.is_set():
        slot = sequence % 12
        roll = f'{prefix}-{index}-{sequence // 12}'
        raw = bytes([((index + sequence) % 251) + 1]) * size
        operation = part(roll, slot, raw)
        record, _ = request_record(bay, 'intake', payload=operation)
        records.append(record)
        sequence += 1
        stop.wait(delay)
    return records


def read_loop(bay, name, expected, stop, start):
    records = []
    start.wait()
    while not stop.is_set():
        record, body = request_record(bay, f'data/{name}', headers={'Range': 'bytes=7-26'})
        record['bytes_match'] = body == expected
        records.append(record)
        stop.wait(.035)
    return records
