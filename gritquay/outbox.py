from gritquay.journal import EVENT_FIELDS


def pending(db, bay):
    return db.execute('SELECT count(*) AS value FROM event WHERE bay=%s AND NOT done',
                      (bay,)).fetchone()['value']


def ready(db, bay, limit):
    return db.execute(f'SELECT {EVENT_FIELDS}, sent_at FROM event WHERE bay=%s AND NOT done '
                      'ORDER BY ordinal LIMIT %s', (bay, limit)).fetchall()


def due(db, bay, ordinal):
    return db.execute("SELECT sent_at IS NULL OR sent_at < clock_timestamp() - interval '1 second' AS due "
                      'FROM event WHERE bay=%s AND ordinal=%s', (bay, ordinal)).fetchone()['due']


def sent(db, bay, ordinal):
    db.execute('UPDATE event SET sent_at=clock_timestamp() WHERE bay=%s AND ordinal=%s',
               (bay, ordinal))


def complete(db, bay, ordinal):
    db.execute('UPDATE event SET done=true WHERE bay=%s AND ordinal=%s', (bay, ordinal))
