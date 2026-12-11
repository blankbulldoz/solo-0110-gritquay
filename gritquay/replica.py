from gritquay.codec import fingerprint
from gritquay.config import other
from gritquay.faults import ReplicaMismatch
from gritquay.journal import append, by_request, head
from gritquay.operations import mutate
from gritquay.outbox import complete
from gritquay.storage import write_lock


def materialize(stations, event):
    bay, target = event['bay'], other(event['origin'])
    if fingerprint(event['payload']) != event['signature']:
        raise ReplicaMismatch('payload signature mismatch')
    with stations.connection(target) as db:
        write_lock(db, bay)
        old = by_request(db, bay, event['request'])
        if old:
            if old != event:
                raise ReplicaMismatch('receipt identity mismatch')
        else:
            if head(db, bay) + 1 != event['ordinal']:
                raise ReplicaMismatch('event out of sequence')
            if mutate(db, bay, event['payload']) != event['result']:
                raise ReplicaMismatch('materialized result mismatch')
            append(db, event, done=True)
    with stations.connection(event['origin']) as db:
        complete(db, bay, event['ordinal'])
