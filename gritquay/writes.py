from gritquay.codec import fingerprint
from gritquay.faults import Rejection
from gritquay.journal import append, by_request, head, receipt
from gritquay.operations import mutate
from gritquay.storage import write_lock


def submit(stations, site, generation, bay, identity, body):
    signature = fingerprint(body)
    with stations.connection(site) as db:
        write_lock(db, bay)
        if previous := by_request(db, bay, identity):
            if previous['signature'] != signature:
                raise Rejection(409, 'request_reused')
            return 200, dict(receipt(previous), duplicate=True)
        result = mutate(db, bay, body)
        event = dict(bay=bay, ordinal=head(db, bay) + 1, request=identity, signature=signature,
                     origin=site, generation=generation, payload=body, result=result)
        append(db, event, done=False)
    return 201, dict(receipt(event), duplicate=False)
