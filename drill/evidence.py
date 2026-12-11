import math

from gritquay.codec import fingerprint


def p99(rows):
    sample = sorted((row['end_ns'] - row['begin_ns']) / 1e6 for row in rows)
    return round(sample[math.ceil(.99 * len(sample)) - 1], 3) if sample else None


def overlaps(record, operation):
    return record['begin_ns'] < operation['end_ns'] and operation['begin_ns'] < record['end_ns']


def verify_receipts(rows, audit):
    accepted = {row['request']: row['value'] for row in rows if row['status'] == 201}
    missing, collisions = [], []
    for side in audit['sites'].values():
        receipts = side['receipts']
        persisted = {row['request']: row for row in receipts}
        if len(receipts) != len(persisted) or len(receipts) != len({row['ordinal'] for row in receipts}):
            collisions.append(side['site'])
        for identity, expected in accepted.items():
            row = persisted.get(identity)
            if row is None or any(row[key] != expected[key] for key in ('ordinal', 'generation', 'origin', 'result')):
                missing.append((side['site'], identity))
    return dict(acknowledged=len(accepted), missing=missing, collisions=collisions,
                equal=audit['equal'], fingerprints={key: side['fingerprints'] for key, side in audit['sites'].items()},
                acknowledgement_digest=fingerprint(accepted))
