from psycopg.types.json import Jsonb


EVENT_FIELDS = 'bay, ordinal, request, signature, origin, generation, payload, result'


def by_request(db, bay, request):
    return db.execute(f'SELECT {EVENT_FIELDS} FROM event WHERE bay=%s AND request=%s',
                      (bay, request)).fetchone()


def head(db, bay):
    return db.execute('SELECT COALESCE(max(ordinal), 0) AS value FROM event WHERE bay=%s',
                      (bay,)).fetchone()['value']


def append(db, event, *, done):
    db.execute('INSERT INTO event (' + EVENT_FIELDS + ', done) VALUES '
               '(%(bay)s, %(ordinal)s, %(request)s, %(signature)s, %(origin)s, '
               '%(generation)s, %(payload)s, %(result)s, %(done)s)',
               dict(event, payload=Jsonb(event['payload']), result=Jsonb(event['result']), done=done))


def receipt(event):
    return {key: event[key] for key in ('bay', 'ordinal', 'request', 'origin', 'generation', 'result')}
