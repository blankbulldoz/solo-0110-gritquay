import time
from concurrent.futures import ThreadPoolExecutor

from gritquay.config import other
from gritquay.faults import Rejection
from gritquay.journal import head
from gritquay.outbox import pending
from gritquay.storage import coherent

MAX_DEBT = 64
WINDOW_SECONDS = 0.45


def position(stations, site, bay):
    with stations.connection(site) as db:
        coherent(db)
        return {'head': head(db, bay), 'pending': pending(db, bay)}


def station_state(stations, bay, route):
    live, target = route['site'], other(route['site'])
    with ThreadPoolExecutor(max_workers=2) as pool:
        primary_future = pool.submit(position, stations, live, bay)
        target_future = pool.submit(position, stations, target, bay)
        primary, candidate = primary_future.result(), target_future.result()
    return dict(route=route, source=primary, candidate=candidate, target=target,
                within_window=primary['pending'] <= MAX_DEBT,
                caught_up=primary['pending'] == 0 and primary['head'] == candidate['head'])


def handover(stations, control, gate, bay, generation, target):
    route = control.route(bay)
    if route['generation'] != generation:
        raise Rejection(409, 'stale_route', current=route)
    if target == route['site']:
        raise Rejection(409, 'already_serving')
    before = station_state(stations, bay, route)
    if not before['within_window']:
        raise Rejection(409, 'too_much_debt', pending=before['source']['pending'])
    if before['source']['pending'] and control.pace(bay)['paused']:
        raise Rejection(409, 'relay_paused', pending=before['source']['pending'])
    deadline = time.monotonic() + WINDOW_SECONDS
    with gate.handover(deadline):
        if control.route(bay) != route:
            raise Rejection(409, 'stale_route', current=control.route(bay))
        while True:
            state = station_state(stations, bay, route)
            remaining = deadline - time.monotonic()
            if remaining > 0 and state['caught_up']:
                return control.move(bay, route, target, state['source']['head'])
            if remaining <= 0:
                raise Rejection(409, 'candidate_behind', **state)
            time.sleep(min(.02, remaining))
