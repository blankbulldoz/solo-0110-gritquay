from gritquay.faults import Rejection
from gritquay.parts import put_part
from gritquay.seals import manifest, publish


def mutate(db, bay, body):
    if manifest(db, bay, body['roll']):
        raise Rejection(409, 'already_sealed')
    if body['op'] == 'part':
        return put_part(db, bay, body)
    return publish(db, bay, body)
