import base64

from gritquay.faults import Rejection


def part_map(db, bay, roll, *, include_bytes=False):
    projection = 'slot, sha256, octet_length(content) AS bytes'
    if include_bytes:
        projection += ', content'
    return db.execute(f'SELECT {projection} FROM part WHERE bay=%s AND roll=%s ORDER BY slot',
                      (bay, roll)).fetchall()


def put_part(db, bay, body):
    roll, slot = body['roll'], body['slot']
    previous = db.execute('SELECT sha256 FROM part WHERE bay=%s AND roll=%s AND slot=%s',
                          (bay, roll, slot)).fetchone()
    if previous and previous['sha256'] != body['sha256']:
        raise Rejection(409, 'part_occupied', slot=slot)
    raw = base64.b64decode(body['data'])
    if not previous:
        db.execute('INSERT INTO part VALUES (%s, %s, %s, %s, %s)',
                   (bay, roll, slot, body['sha256'], raw))
    return {'roll': roll, 'slot': slot, 'sha256': body['sha256'],
            'bytes': len(raw), 'new_part': previous is None}
