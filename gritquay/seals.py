from gritquay.codec import digest
from gritquay.faults import Rejection
from gritquay.parts import part_map


def manifest(db, bay, roll):
    return db.execute('SELECT roll, count, bytes, sha256 FROM seal WHERE bay=%s AND roll=%s',
                      (bay, roll)).fetchone()


def publish(db, bay, body):
    roll, count = body['roll'], body['count']
    parts = part_map(db, bay, roll, include_bytes=True)
    claimed = set(range(count))
    actual = {part['slot'] for part in parts}
    if claimed != actual:
        raise Rejection(409, 'layout_conflict', missing=sorted(claimed - actual),
                        extra=sorted(actual - claimed))
    contents = b''.join(part['content'] for part in parts)
    if digest(contents) != body['sha256']:
        raise Rejection(422, 'bad_roll_digest')
    db.execute('INSERT INTO seal VALUES (%s, %s, %s, %s, %s)',
               (bay, roll, count, len(contents), body['sha256']))
    return dict(roll=roll, count=count, bytes=len(contents), sha256=body['sha256'])
